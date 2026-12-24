#!/usr/bin/env python3
"""Read Dunedin's weekly Bookbus stops and the linked service break."""
import argparse
import html
import unicodedata
from datetime import datetime
from html import unescape
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402
import nztime  # noqa: E402

HOST = "www.dunedinlibraries.govt.nz"
BASE = "https://" + HOST
URL = BASE + "/locationhours/bookbus"
OWNER = "Dunedin Public Libraries, Dunedin City Council"
DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday")
CODES = {day[:3]: day for day in DAYS}
CODES.update(Tues="Tuesday", Thur="Thursday")
TIME = r"((?:1[0-2]|[1-9])\.[0-5]\d[ap]m)"
NOTE = ("Regular weekly timetable only. Read service breaks and individual stop conditions first. "
        "No notice does not confirm service. Actual visits and other changes are unknown.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(text):
    return " ".join(unescape(text).split())



def fetch(url, now):
    page = nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=15, max_bytes=1_000_000, same_page=True)
    if ("\ufffd" in page or not page.rstrip().endswith("</html>")
            or re.findall('<meta property="og:url" content="([^"]+)"', page) != [url]):
        raise ValueError("Wrong or incomplete library page")
    empty_page.no_next_page(page)
    stamp, = re.findall(r'<meta name="last_modified" content="([^"]+)"', page)
    modified = datetime.strptime(stamp, "%d %b %Y").date()
    if modified > now.date():
        raise ValueError("Future modification date")
    return page, modified.isoformat()


def notice(page, now):
    intro, = re.findall(r'<p class="lead"></p>(.*?)<h3>WHERE DO WE VISIT\?</h3>', page, re.S)
    intro = re.sub(r"<!--.*?-->", "", intro, flags=re.S)
    if "<a " not in intro and not re.search("christmas|holiday|closed|suspend|cancel|action-button", intro, re.I):
        return None
    link, = re.findall(r'<a href="([^"]+)"\s+class="btn action-button btn-default"', intro)
    if intro.count("<a ") != 1 or not re.fullmatch(re.escape(BASE) + "/article/[a-z0-9-]+", link):
        raise ValueError("Unrecognised service notice")
    article, modified = fetch(link, now)
    published, = re.findall('<meta property="article_date" content="([^"]+)"', article)
    stamp = datetime.fromisoformat(published)
    if stamp.tzinfo is None or stamp > now:
        raise ValueError("Unverified holiday article date")
    paragraph, = re.findall(r"<h4>Mobile libraries</h4>\s*<p><strong>Bookbus</strong>(.*?)</p>", article, re.S)
    text = clean(paragraph.replace("<strong>", "").replace("</strong>", ""))
    match = re.fullmatch(r": The last day of service for the Bookbus is (.+?)\. Regular service will resume on (.+?)\.", text)
    if not match:
        raise ValueError("Unrecognised Bookbus notice")
    dates = []
    for value in match.groups():
        day = datetime.strptime(value.replace(",", ""), "%A %d %B %Y").date()
        if day.strftime("%A") != value.split()[0].rstrip(","):
            raise ValueError("Notice weekday mismatch")
        dates.append(day)
    last, resumes = dates
    if last >= resumes:
        raise ValueError("Inconsistent break dates")
    return dict(source_url=link, article_date=published, modified=modified,
                last_service=last.isoformat(), regular_service_resumes=resumes.isoformat(),
                break_in_effect=last < now.date() < resumes, past_break=now.date() >= resumes)


def stop_rows(left, right):
    name, = re.findall(r"^<strong>([^<]+)</strong><br />", left)
    times = left.split("<br />")[1:]
    blank, *places = right.split("<br />")
    if blank.strip() or len(times) != len(places) or not clean(name):
        raise ValueError("Unpaired visit")
    for slot, location in zip(times, places):
        m = re.fullmatch(r"([A-Za-z]+): " + TIME + r" [-–] " + TIME, clean(slot))
        if not m or m[1] not in CODES or "<" in location or not clean(location):
            raise ValueError("Unknown day, time or stop")
        if datetime.strptime(m[2], "%I.%M%p") >= datetime.strptime(m[3], "%I.%M%p"):
            raise ValueError("Invalid visit interval")
        yield dict(suburb=clean(name), day=CODES[m[1]], start=m[2], end=m[3], location=clean(location))


def stops(page):
    if (page.count("<table") != 1 or page.count("</table>") != 1
            or "<h1>Mobile Libraries</h1>" not in page or "<h3>Bookbus Locations</h3>" not in page):
        raise ValueError("Timetable not found")
    (key, body), = re.findall(
        r'<table [^>]*id="(table\d+)"[^>]*><tbody><tr><th id="\1r1c1">\s*Suburb, Day &amp; Time</th>'
        r'<th id="\1r1c2">Location</th></tr>(.*?)</tbody></table>', page, re.S)
    cells = re.findall(rf'<tr><td headers="{key}r1c1">(.*?)</td><td headers="{key}r1c2">(.*?)</td></tr>', body, re.S)
    if len(cells) != body.count("<tr") or len(cells)*2 != body.count("<td"):
        raise ValueError("Changed column layout")
    rows = [r for pair in cells for r in stop_rows(*pair)]
    if (len({r["suburb"] for r in rows}) != len(cells)
            or len({(r["suburb"], r["day"], r["start"]) for r in rows}) != len(rows)
            or {r["day"] for r in rows} != set(DAYS)):
        raise ValueError("Duplicate suburb or incomplete week")
    return rows


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--suburb", help="Exact suburb ignoring case and macrons")
    parser.add_argument("--day", type=str.title, choices=DAYS)
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.suburb is not None and not plain(args.suburb):
            raise Invalid("Enter a suburb from the timetable")
        now = nztime.now()
        page, modified = fetch(URL, now)
        rows = stops(page)
        selected = [r for r in rows if (not args.day or args.day == r["day"])
                    and (not args.suburb or plain(args.suburb.strip()) == plain(r["suburb"]))]
        if not selected:
            raise Invalid("No matching weekly stop. Omit the filters for the complete table.")
        holiday = notice(page, now)
        meta = provenance(URL, OWNER, licence="© Dunedin City Council. All rights reserved.", latest_data=modified)
        meta.update(local_date=now.date().isoformat(), zone="Pacific/Auckland", service_break=holiday, note=NOTE,
                    total=len(rows), returned=len(selected), paging_complete=True, date_basis="Page last modified")
        return result_envelope(selected, meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(2 if isinstance(exc, Invalid) else 6,
                              str(exc) if isinstance(exc, Invalid) else "Cannot confirm timetable or holiday notice.",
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
        print(OWNER, URL, "modified", meta["latest_data"], "retrieved", meta["retrieved_at"])
        print(NOTE, meta["local_date"], meta["zone"])
        holiday = meta["service_break"]
        if holiday:
            print("Last service {last_service}, resumes {regular_service_resumes}. "
                  "Break in effect {break_in_effect}. {source_url} ({article_date})".format(**holiday))
        print("{returned} of {total} weekly stops".format(**meta))
        for r in data["results"]:
            print("{suburb} | {day} {start}–{end} | {location}".format(**r))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
