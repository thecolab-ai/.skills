#!/usr/bin/env python3
"""Read the fee tables on an individual DOC Great Walk page."""
import argparse
from datetime import date
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import nztime  # noqa: E402

ROOT = "https://www.doc.govt.nz"
INDEX = ROOT + "/parks-and-recreation/things-to-do/walking-and-tramping/great-walks/"
SUMMARY = ROOT + "/about-us/our-role/managing-conservation/recreation-management/great-walks-management/pricing/"
OWNER = "Department of Conservation (NZ)"
CREDIT = "Crown copyright. CC BY 4.0 with exceptions. Tables reformatted."
TRACKS = {
    "abel": ("Abel Tasman Coast Track",
        "nelson-tasman/places/abel-tasman-national-park/things-to-do/tracks/abel-tasman-coast-track/"),
    "heaphy": ("Heaphy Track",
        "nelson-tasman/places/kahurangi-national-park/things-to-do/tracks/heaphy-track/"),
    "kepler": ("Kepler Track",
        "fiordland/places/fiordland-national-park/things-to-do/tracks/kepler-track/"),
    "waikaremoana": ("Lake Waikaremoana Great Walk",
        "east-coast/places/te-urewera/things-to-do/tracks/lake-waikaremoana-great-walk/"),
    "milford": ("Milford Track",
        "fiordland/places/fiordland-national-park/things-to-do/tracks/milford-track/"),
    "paparoa": ("Paparoa Track",
        "west-coast/places/paparoa-national-park/things-to-do/tracks/paparoa-track/"),
    "rakiura": ("Rakiura Track",
        "southland/places/stewart-island-rakiura/rakiura-national-park/things-to-do/rakiura-track/"),
    "routeburn": ("Routeburn Track",
        "fiordland/places/fiordland-national-park/things-to-do/tracks/routeburn-track/"),
    "tongariro": ("Tongariro Northern Circuit",
        "central-north-island/places/tongariro-national-park/things-to-do/tracks/tongariro-northern-circuit/"),
    "whanganui": ("Whanganui Journey",
        "manawatu-whanganui/places/whanganui-national-park/things-to-do/tracks/whanganui-journey/"),
}
SPECIAL = {
    "milford": ["Huts"],
    "abel": ["Huts", "Campsites"],
    "routeburn": ["Huts", "Campsites"],
    "kepler": ["Iris Burn and Moturau huts", "Luxmore Hut", "Campsites"],
    "paparoa": ["Ces Clark Hut fees", "Moonlight Tops Hut fees", "Pororari Hut fees"],
    "whanganui": ["All Whanganui Journey huts (excluding Whakahoro Bunkroom)", "Whakahoro Bunkroom",
                  "Whanganui Journey campsites (excluding Ohinepane and Whakahoro)", "Ohinepane and Whakahoro campsites"],
}
HEADERS = ["Date range", "Adult NZ 18 + years", "Adult INT 18+ years", "Child NZ 5 to 17 years",
           "Child INT 0 to 17 years", "Infant NZ 0 to 4 years"]
MONTHS = "January February March April May June July August September October November December".split()


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def check_ranges(ranges):
    if ranges == ["All year"]:
        return
    # Check that the published rows partition a year, without assigning a fee to any travel date.
    days = set()
    for label in ranges:
        match = re.fullmatch(r"(\d+) (?:([A-Za-z]+)\s*)?[-–]\s*(\d+) ([A-Za-z]+)", label)
        if not match:
            raise ValueError("Unexpected fee date range")
        d1, m1, d2, m2 = match.groups()
        start = date(2000, MONTHS.index(m1 or m2) + 1, int(d1)).timetuple().tm_yday
        end = date(2000, MONTHS.index(m2) + 1, int(d2)).timetuple().tm_yday
        span = set(range(start, end+1)) if end >= start else set(range(start, 367)) | set(range(1, end+1))
        if days & span:
            raise ValueError("Overlapping fee rows")
        days.update(span)
    if len(days) != 366:
        raise ValueError("Missing fee period")


def fees(table, name):
    if re.search(r"colspan|rowspan|<sup", table):
        raise ValueError("Changed fee cells or new footnotes")
    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    if not rows or len(rows) != table.count("</tr>") or len(rows) != len(re.findall(r"<tr\b", table)):
        raise ValueError("Incomplete fee table")
    headers = [clean(x) for x in re.findall(r"<th\b[^>]*>(.*?)</th>", rows[0], re.S)]
    if headers != HEADERS or table.count("</th>") != 6 or table.count("</td>") != 6 * (len(rows)-1):
        raise ValueError("Unexpected age, visitor or fee columns")
    results = []
    for row in rows[1:]:
        period, *prices = [clean(x) for x in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)]
        if len(prices) != 5 or not all(re.fullmatch(r"Free|\$\d+(?:\.\d{2})?", v) for v in prices):
            raise ValueError("Missing or unexpected fee")
        results.append(dict(facility=name, period=period, fees=dict(zip(headers[1:], prices))))
    check_ranges([r["period"] for r in results])
    return results


def parse(page, track, today):
    if "</html>" not in page or "\ufffd" in page or re.search(r'rel="next"', page):
        raise ValueError("Incomplete or paginated track page")
    title, = re.findall(r"<title>(.*?)</title>", page, re.S)
    if clean(title).split(":")[0] != TRACKS[track][0]:
        raise ValueError("Wrong track page")
    section, = re.findall(r'<doc-accordion-item header-text="Fees and bookings">(.*?)</doc-accordion-item>', page, re.S)
    text = clean(section)
    season, = re.findall(r"Bookings are open for the (20\d\d/\d\d) season", text)
    year = int(season[:4])
    if (year + 1) % 100 != int(season[-2:]) or today > date(year + 1, 6, 30) or year > today.year:
        raise ValueError("Unexpected or expired booking season")
    tables = re.split(r"<table\b[^>]*>(.*?)</table>", section, flags=re.S)
    expected = SPECIAL.get(track, ["Hut fees", "Campsite fees"])
    if (len(tables[1::2]) != len(expected) or section.count("</table>") != len(expected)
            or len(re.findall(r"<table\b", section)) != len(expected)
            or text.count("Prices are per person, per night.") != len(expected)):
        raise ValueError("Changed table count or price basis")
    results = []
    for i, label in enumerate(expected):
        headings = re.findall(r"<h[34]\b[^>]*>(.*?)</h[34]>", tables[i*2], re.S)
        if not headings or clean(headings[-1]) != label:
            raise ValueError("Missing or changed facility")
        results.extend(fees(tables[i*2+1], label))
    notice = ("Track page only. NZ = New Zealand visitors, INT = international. NZ rate eligibility unverified. "
              "Booking season is context only. Fee effective year and page update time unknown. "
              "DOC's summary can differ, especially in October.")
    if track == "waikaremoana":
        notice += (" At verification DOC's summary had different child terms for international ages 0–4 "
                   "and non-summer campsites. Those charges are uncertain.")
    return results, season, notice


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("track", choices=TRACKS)
    parser.add_argument("--json", action="store_true")
    url = INDEX
    try:
        args = parser.parse_args(argv)
        title, path = TRACKS[args.track]
        url = ROOT + "/parks-and-recreation/places-to-go/" + path
        page = nzfetch.fetch_text(url, allowed_hosts={"www.doc.govt.nz"}, timeout=15, max_bytes=1_000_000)
        rows, season, notice = parse(page, args.track, nztime.now().date())
    except InputError as exc:
        code, message, retry = 2, str(exc), None
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = str(exc), exc.retry_after
    except ValueError as exc:
        code, message, retry = 6, f"Cannot verify DOC fees: {exc}", None
    else:
        meta = provenance(url, OWNER, licence=CREDIT)
        meta.update(track=title, booking_season=season, notice=notice, comparison_url=SUMMARY,
                    units="NZD per person per night", total=len(rows), returned=len(rows), paging_complete=True)
        if args.json:
            print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
        else:
            print(title, meta["units"], "Booking season " + season, sep=" | ")
            print(notice, SUMMARY)
            print(len(rows), "fee rows")
            for row in rows:
                print(row["facility"], row["period"], sep=" | ")
                print(" | ".join(f"{key} {price}" for key, price in row["fees"].items()))
            print(OWNER, CREDIT, url, "retrieved", meta["retrieved_at"])
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(url, OWNER), retry_after=retry)))
    else:
        print(f"{url} | {message}", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
