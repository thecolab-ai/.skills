#!/usr/bin/env python3
"""Read this week's dated animal presentations at Orana Wildlife Park."""
import argparse
from collections import defaultdict
from datetime import date, datetime, timedelta
from html import unescape
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

OWNER = "Orana Wildlife Park"
HOST = "www.oranawildlifepark.co.nz"
URL = "https://" + HOST + "/animal-presentations/"
HOURS = "Open Daily:* 10:00am – 5:00pm Last admission 4:00pm *Excluding December 25"
NOTE = ("Published week only, including past slots. Times as printed on a 12-hour clock during park hours. "
        "* marks hand feed opportunities. Animal participation and live availability unknown. "
        "Blank dates have no verified listings. The general schedule is excluded.")
HIDDEN = re.compile(r"<(?:s|strike|del|template|noscript)\b|\shidden\b|aria-hidden=['\"]?true|"
                    r'line-through|display\s*:\s*none|visibility\s*:\s*hidden|class=["\']hidden\b', re.I)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def require(ok):
    if not ok:
        raise ValueError("unverified schedule")


def text(fragment):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def one(pattern, body):
    match, = re.findall(pattern, body, re.S)
    return match


def announcements(page):
    # Rotating slides use aria-hidden for all but the first message.
    if "Site announcement" not in page and "AnnouncementBar" not in page:
        return []
    bar = one(r'aria-label="Site announcement"[^>]*>(.*?)</astro-island>', page)
    slides = re.findall(r'<div\b[^>]*>(.*?)</div>', bar, re.S)
    notices = []
    for slide in slides:
        # Keep the entire message, including nested or adjacent spans.
        # The optional trailing link is a separate call to action.
        message = slide.strip()
        if message.endswith("</a>"):
            message = message.rpartition("<a")[0].rstrip()
        require(message.startswith("<span") and message.endswith("</span>")
                and message.count("<span") == message.count("</span>"))
        notices.append(text(message))
    require(notices and len(notices) == bar.count("<div") and all(notices)
            and "\ufffd" not in "".join(notices))
    return notices


def structured(table, dates, skipped):
    events = defaultdict(list)
    total = 0
    for day in dates:
        key = day.strftime("%A").lower()
        try:
            kind, entries = table[key]
            require(kind == 1 and isinstance(entries, list))
        except (KeyError, TypeError, ValueError):
            skipped.append(f"{day} missing day data")
            continue
        total += len(entries)
        for pos, entry in enumerate(entries, 1):
            try:
                code, fields = entry
                a, activity = fields["activity"]
                b, clock = fields["time"]
                require(code == a == b == 0 and isinstance(clock, str))
                events[day, clock].append(activity)
            except (TypeError, KeyError, ValueError):
                skipped.append(f"{day} item {pos}")
    return events, total


def visible_grid(section, dates, skipped):
    parts = re.split(r"(<time\b[^>]*>.*?</time>)", section, flags=re.S)
    intro = parts[0]
    require(not HIDDEN.search(intro) and "*Hand feed opportunities." in text(intro))
    headers = re.findall(r"<div data-day-column[^>]*>(.*?)</div>", intro, re.S)
    first, *labels = headers
    require(first == "General Schedule" and len(labels) == 7)
    for label, day in zip(labels, dates):
        require(label in {day.strftime("%A, %d %b"), day.strftime("%A, %d %b").replace(", 0", ", ")})
    slots = defaultdict(list)
    for position, (heading, block) in enumerate(zip(parts[1::2], parts[2::2]), 1):
        clock = text(heading)
        # The grid ends before the two scroll fades and the ticket button.
        block = re.split(r"(?<=</div>)\s*</div>", block, maxsplit=1)[0]
        cells = re.findall(r"<div\b[^>]*>.*?</div>", block, re.S)
        if (HIDDEN.search(heading) or len(cells) != 8
                or not re.fullmatch(r"(?:10|11|12|[1-4]):[0-5]\d", clock)):
            skipped.append(f"Unverified time row {position}")
            continue
        # The first column holds generic examples, never a fallback for an empty day.
        for day, cell in zip(dates, cells[1:]):
            value = text(cell).removesuffix(" Info")
            if value:
                slots[day, clock].append(None if HIDDEN.search(cell) else value)
    return slots


def has_next(page):
    # HTML link relations are case-insensitive, space-separated tokens.
    relations = re.findall(r"""\srel\s*=\s*("[^"]*"|'[^']*'|[^\s>]+)""", page, re.I)
    return any("next" in value.strip("\"'").casefold().split() for value in relations)


def parse(raw, today):
    page = re.sub(r"<!--.*?-->|<(script|svg|style)\b.*?</\1>", "", raw, flags=re.S | re.I)
    require(page.count("</html>") == 1 and not has_next(page))
    require(one(r'<link rel="canonical" href="([^"]+)"', page) == URL)
    notices = announcements(page)
    hours = one(r"<h3\b[^>]*>Open Daily:.*?</h3>.*?Last admission.*?</p>", page)
    require(not HIDDEN.search(hours) and text(hours) == HOURS)
    opening, section = one(r'(<astro-island [^>]*\bprops="[^"]*weekStart[^"]*"[^>]*>)(.*?)</astro-island>', page)
    require(not HIDDEN.search(opening))
    props = json.loads(unescape(one(r' props="([^"]+)"', opening)))
    data = props["data"][1]
    require(data["_type"] == [0, "section.timetable"])
    table = data["timetable"][1]
    start = date.fromisoformat(table["weekStart"][1])
    require(start.weekday() == 0 and start <= today)
    dates = [start + timedelta(days=i) for i in range(7)]
    skipped, results = [], []
    events, total = structured(table, dates, skipped)
    slots = visible_grid(section, dates, skipped)
    for day, clock in sorted(dict.fromkeys([*slots, *events]), key=lambda key: key[0]):
        key = (day, clock)
        values = slots[key]
        if (len(values) != 1 or not values[0] or "\ufffd" in values[0]
                or len(events[key]) != 1 or not isinstance(events[key][0], str)
                or events[key][0].rstrip().endswith("*") != values[0].endswith("*")
                or not plain(values[0]) or plain(events[key][0]) != plain(values[0])
                or (day.month, day.day) == (12, 25)):
            names = [name for name in events[key] + values if isinstance(name, str) and name]
            label = " / ".join(dict.fromkeys(names)) or "(unnamed)"
            skipped.append(f"{day} {clock} {label} missing, conflicting or unreadable")
            continue
        results.append(dict(date=day.isoformat(), time_label=clock, presentation=values[0],
                            hand_feed_marked=values[0].endswith("*")))
    if not results:
        require(not total and not skipped and not slots)
        # With no time rows, only the legend and eight column labels should remain.
        tail = section.rsplit("data-day-column", 1)[-1].partition("</div>")[2]
        require(not text(tail) and "</section>" in tail)
    meta = provenance(URL, OWNER, latest_data=start.isoformat())
    meta.update(week_start=start.isoformat(), week_end=dates[-1].isoformat(), timezone="Pacific/Auckland",
                hours=HOURS, warning=NOTE, total=total, returned=len(results), skipped=skipped,
                skipped_count=len(skipped), partial=bool(skipped), paging_complete=True,
                dates_without_verified_entries=[d.isoformat() for d in dates if not any(
                    r["date"] == d.isoformat() for r in results)])
    meta["announcements"] = notices
    if notices:
        meta["warning"] = ("Park announcements | " + " | ".join(notices)
                           + " | Closures override regular hours and the timetable. " + NOTE)
    if not results:
        meta["warning"] += " No presentations listed for this week. Activities unknown."
    if today > dates[-1]:
        meta["warning"] += " This week has ended. The current schedule is unknown."
    return result_envelope(results, meta)


def lookup(args):
    meta = provenance(URL, OWNER)
    if args not in ([], ["--json"]):
        return error_envelope(2, "Expected only optional --json", meta)
    try:
        body, _, final_url = nzfetch.fetch_bytes(URL, allowed_hosts={HOST}, timeout=18, expect_json=False)
        if final_url != URL:
            return error_envelope(6, "Unexpected timetable redirect", meta)
        return parse(body.decode("utf-8", "replace"), datetime.now(NZ).date())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, IndexError, TypeError, OverflowError):
        return error_envelope(6, "Unverified timetable, date, hand feed key, hours or park announcements", meta)


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if args in (["-h"], ["--help"]):
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--json", action="store_true")
        parser.print_help()
        return 0
    data = lookup(args)
    m = data["meta"]
    if "--json" in args:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(URL, data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, URL, "retrieved", m["retrieved_at"])
        print(m["warning"])
        print(m["week_start"], "through", m["week_end"], m["timezone"], "Regular hours", HOURS)
        print(m["returned"], "verified,", m["total"], "source entries, one page")
        if m["dates_without_verified_entries"]:
            print("No verified entries", *m["dates_without_verified_entries"])
        for issue in m["skipped"]:
            print("Partial, skipped", issue)
        for row in data["results"]:
            print(row["date"], row["time_label"], row["presentation"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
