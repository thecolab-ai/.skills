#!/usr/bin/env python3
"""Read Splash Palace regular hours, dated exceptions and notices together."""
import argparse
from datetime import datetime
from html import unescape
import json
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import nztime  # noqa: E402

HOST = "www.splashpalace.co.nz"
URL = "https://" + HOST + "/02-visit/opening-hours"
OWNER = "Invercargill City Council"
WEEK = "monday to friday", "saturday and sunday"
SCHOOL, PUBLIC = "school holidays", "public holidays"
EXPECTED = {"Main facility": (*WEEK, PUBLIC), "Hydroslides": (*WEEK, SCHOOL, PUBLIC),
            "Leisure Pool": (*WEEK, SCHOOL, PUBLIC), "Learners pool": (WEEK[1], SCHOOL),
            "Liquid Cafe": WEEK}
TIME = r"(?:1[0-2]|[1-9])(?:[.:][0-5]\d)?[ap]m"
NOTE = ("Regular hours are undated. Read facility limits, dated exceptions and notices together. "
        "Amenity hours may extend outside facility hours. Overlapping schedules, missing days and "
        "current availability require confirmation with Splash Palace.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(text):
    return " ".join(unescape(text).split())


def notices(page, now):
    alerts = re.findall(r'<section class="global-alert\b(.*?)</section>', page, re.S)
    if len(alerts) != page.count('>Alert</h2>') or len(alerts) != page.count('class="global-alert'):
        raise ValueError("Unrecognised alert")
    output = []
    for alert in alerts:
        published, = re.findall(r'data-last-published="([^"]+)"', alert)
        stamp = datetime.fromisoformat(published.replace("Z", "+00:00"))
        title, = re.findall(r'<h3 class="title">([^<]+)</h3>', alert)
        message, = re.findall(r'<div class="mc-rich-text__actual [^"]*">(.*?)</div>', alert, re.S)
        body = clean(re.sub("<[^>]+>", " ", message))
        if not body or not clean(title) or stamp.tzinfo is None or stamp > now or "<div" in message:
            raise ValueError("Incomplete alert")
        output.append(dict(title=clean(title), text=body, last_published=published))
    return output


def date_label(text):
    day = datetime.strptime(text, "%A %d %B %Y").date()
    if day.strftime("%A") != text.split()[0]:
        raise ValueError("Weekday mismatch")
    return day


def fields(cell):
    cell = cell.strip().removesuffix("<br>").strip()
    match = re.fullmatch(r"([^<]+?)(?:<br><em>([^<]+)</em>)?", cell)
    if not match:
        raise ValueError("Unexpected hours cell")
    return clean(match[1]), clean(match[2] or "")


def check_hours(value):
    if value != "CLOSED" and not re.fullmatch(TIME + r"(?: to |\s*[-‐‑‒–—―−]\s*)" + TIME, value):
        raise ValueError("Unknown time or closure")


class PagingGuard(HTMLParser):
    def handle_starttag(self, tag, attrs):
        if any(k == "rel" and v and "next" in v.casefold().split() for k, v in attrs):
            raise ValueError("Unexpected pagination")


def visit_details(main):
    phones = {clean(v) for v in re.findall(r'<a href="tel:[^"]+">([0-9() +]+)</a>', main)}
    addresses = re.findall(r"<p>Splash Palace<br>([^<]+)<br>(Invercargill [0-9]{4})\s*</p>", main)
    parking = re.findall(r"<h2>Visit us</h2>\s*<p>([^<]*park[^<]*)</p>", main, re.I)
    return dict(phone=phones.pop() if len(phones) == 1 else None,
                address=clean(", ".join(addresses[0])) if len(addresses) == 1 else None,
                parking=clean(parking[0]) if len(parking) == 1 else None)


def regular_row(name, expected, label, extra, hours, second):
    if plain(label) != expected:
        raise ValueError("Unexpected day label")
    check_hours(hours)
    row = dict(period=label, hours=hours)
    if name == "Leisure Pool":
        if plain(extra) != "waves and sprays running":
            raise ValueError("Missing waves label")
        check_hours(second)
        row["waves_and_sprays"] = second
    elif extra or second:
        raise ValueError("Unexpected paired hours")
    return row


def parse(page, now, skipped=None):
    if skipped is None:
        skipped = []
    guard = PagingGuard()
    guard.feed(page)
    guard.close()
    if ("<title>Opening Hours - Splash Palace</title>" not in page or "\ufffd" in page
            or not page.rstrip().endswith("</html>")):
        raise ValueError("Wrong page or encoding")
    main, = re.findall("<main>(.*?)</main>", page, re.S)
    tables = re.findall(r"<table><thead><tr>(.*?)</tr></thead><tbody>(.*?)</tbody></table>", main, re.S)
    if not tables or len(tables) != main.count("<table") or main.count("</table>") != len(tables):
        raise ValueError("Incomplete hours tables")
    groups, exceptions = [], []
    names = {plain(area): area for area in EXPECTED}
    for header, body in tables:
        dated = re.fullmatch(r"<th>Date\s*</th><th>Hours\s*</th>", header)
        if dated:
            if exceptions or groups:
                raise ValueError("Unexpected second timetable")
            name = "Dated hours"
        else:
            title, = re.findall(r'^<th colspan="2">([^<]+)<br></th>$', header)
            name = names.get(plain(title))
            if not name:
                raise ValueError("Unknown facility")
        lines = re.findall(r"<tr\b.*?</tr>", body, re.S)
        if (not lines or body.count("<tr") != len(lines) or "rowspan" in body
                or not dated and len(lines) != len(EXPECTED[name])):
            raise ValueError("Missing or merged rows")
        rows = []
        previous = None
        missing = set()
        periods = set()
        for index, line in enumerate(lines):
            period = f"row {index + 1}" if dated else EXPECTED[name][index]
            try:
                pair = re.fullmatch(r"<tr><td>(.*?)</td><td>(.*?)</td></tr>", line, re.S)
                if not pair:
                    raise ValueError("Incomplete hours cells")
                left, right = pair.groups()
                label, extra = fields(left)
                if dated:
                    period = label or period
                    dates = re.split(r"\s+[-‐‑‒–—―−]\s+", label)
                    begin, end = date_label(dates[0]), date_label(dates[-1])
                    if len(dates) > 2 or end < begin or extra:
                        raise ValueError("Invalid date range")
            except ValueError:
                skipped.append(f"{name}: {period}")
                missing.add(index)
                continue
            # Validate readable periods even when their hours are damaged.
            if dated:
                if previous:
                    last_index, last_end = previous
                    gap = (begin - last_end).days
                    if gap < index - last_index or (index == last_index + 1 and gap != 1):
                        raise ValueError("Overlapping or incomplete date range")
                previous = index, end
            else:
                key = plain(label)
                if key in periods and key in EXPECTED[name]:
                    raise ValueError("Duplicate day category")
                periods.add(key)
            try:
                hours, second = fields(right)
                if not dated:
                    rows.append(regular_row(name, period, label, extra, hours, second))
                    continue
                if second:
                    raise ValueError("Unexpected paired hours")
                if hours != "Normal hours resume":
                    check_hours(hours)
            except ValueError:
                skipped.append(f"{name}: {period}")
                missing.add(index)
                continue
            exceptions.append(dict(period=label, hours=hours, start=begin.isoformat(),
                                   end=end.isoformat(), past=end < now.date()))
        if dated:
            if not exceptions:
                raise ValueError("Unreadable dated hours")
            # A damaged cell is local to its row. A missing holiday or a
            # contradictory, readable schedule still invalidates the page.
            if "Christmas" in page and (
                    len(lines) < 3
                    or (0 not in missing and exceptions[0]["start"][5:] > "12-24")
                    or (len(lines) - 1 not in missing and exceptions[-1]["hours"] != "Normal hours resume")
                    or not (any(r["start"].endswith("-12-25") and r["hours"] == "CLOSED" for r in exceptions)
                            or any("25 December" in lines[i] for i in missing))):
                raise ValueError("Christmas exceptions incomplete")
        else:
            groups.append(dict(area=name, schedule=rows))
    labels = re.findall(r'<span class="mc-accordion__heading-text">([^<]+)</span>', main)
    if ([plain(label).removesuffix(" hours") for label in labels] != list(names)
            or [group["area"] for group in groups] != list(EXPECTED)
            or not all(group["schedule"] for group in groups)):
        raise ValueError("Missing facility")
    alerts = notices(page, now)
    if "Christmas" in page and not exceptions:
        raise ValueError("Christmas exceptions incomplete")
    return groups, exceptions, alerts


def fetch_page(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={HOST}, timeout=18, max_bytes=1_000_000,
        expect_json=False)
    requested, received = urlsplit(url), urlsplit(final)
    if (received.scheme != "https" or received.hostname != requested.hostname
            or received.path.removesuffix("/") != requested.path.removesuffix("/")
            or received.query):
        raise ValueError("Redirect changed the requested source page")
    return body.decode("utf-8", "replace")


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--json", action="store_true")
    try:
        parser.parse_args(argv)
        page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", fetch_page(URL), flags=re.S | re.I)
        now = nztime.now()
        skipped = []
        groups, exceptions, alerts = parse(page, now, skipped)
        main, = re.findall("<main>(.*?)</main>", page, re.S)
        meta = provenance(URL, OWNER, licence="© Splash Palace. No open licence found.")
        meta.update(note=NOTE, zone="Pacific/Auckland", latest_data=None, local_date=now.date().isoformat(),
                    visit=visit_details(main), partial=bool(skipped), skipped=skipped, skipped_count=len(skipped),
                    dated_hours=exceptions, notices=alerts, total=len(groups), paging_complete=True,
                    exception_coverage="Only displayed rows. Empty or expired dates leave exceptions unknown.")
        if skipped:
            meta["note"] += " Partial timetable. Missing periods are unknown, including any exceptions."
        return result_envelope(groups, meta)
    except nzfetch.FetchError as exc:
        blocked = isinstance(exc, nzfetch.Blocked) or exc.status == 405
        return error_envelope(4 if blocked else 5, "Site blocked. Try a home connection." if blocked
                              else "Splash Palace unavailable.", provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(2 if isinstance(exc, Invalid) else 6,
                              str(exc) if isinstance(exc, Invalid) else "Cannot confirm hours and exceptions. Check venue.",
                              provenance(URL, OWNER))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(OWNER, URL, meta["retrieved_at"], meta["zone"])
        print(meta["note"], meta["exception_coverage"])
        if meta["partial"]:
            print("Skipped", meta["skipped_count"], *meta["skipped"])
        for key, value in meta["visit"].items():
            if value:
                print(key.capitalize(), value)
        for notice in meta["notices"]:
            print(notice["last_published"], notice["title"], notice["text"])
        for row in meta["dated_hours"]:
            print(row["period"], row["hours"], "(past)" if row["past"] else "")
        for group in data["results"]:
            print(group["area"])
            for row in group["schedule"]:
                print(row["period"], row["hours"])
                if "waves_and_sprays" in row:
                    print("  Waves and sprays", row["waves_and_sprays"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
