#!/usr/bin/env python3
"""Read AIP's Australian wholesale terminal gate prices."""
import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://aip.com.au/pricing/terminal-gate-prices/"
OWNER = "Australian Institute of Petroleum"
CITIES = ("Sydney", "Melbourne", "Brisbane", "Adelaide", "Darwin", "Perth", "Hobart")
HEADINGS = {
    "Petrol (ULP, cents per litre, inclusive of GST)": "ulp",
    "Diesel (cents per litre, inclusive of GST)": "diesel",
}
TABLE = re.compile(r'<h2>([^<]+)</h2>\s*<div class="tgptable table-wrap">\s*'
                   r'(<table [^>]*class="tgptable"[^>]*>.*?</table>)', re.S)


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def parse_date(label):
    clean = re.sub(r"(?<=\d)(st|nd|rd|th)\b", "", label)
    day = datetime.strptime(clean, "%A, %d %B %Y").date()
    if day.strftime("%A") != clean.split(",")[0]:
        raise ValueError("Inconsistent weekday in price table")
    return day


def parse_tables(html, today):
    tables = {}
    dates = []
    matches = TABLE.findall(html)
    if len(matches) != 2 or {title for title, _ in matches} != HEADINGS.keys():
        raise ValueError("Missing or changed AIP fuel tables or units")
    for title, fragment in matches:
        rows = ET.fromstring(fragment).findall("tr")
        if len(rows) != len(CITIES) + 1:
            raise ValueError("Unexpected city count in AIP table")
        header = [cell.text or "" for cell in rows[0].findall("th")]
        if len(header) != 6 or header[0] != "Location":
            raise ValueError("Expected five published dates")
        days = [parse_date(label) for label in header[1:]]
        if days != sorted(set(days)) or (dates and days != dates):
            raise ValueError("Duplicate, unordered or mismatched price dates")
        dates = days
        prices = {}
        for row in rows[1:]:
            cells = ["".join(td.itertext()).strip() for td in row.findall("td")]
            if len(cells) != 6 or cells[0] not in CITIES or cells[0] in prices:
                raise ValueError("Unexpected AIP row or duplicate city")
            if any(not re.fullmatch(r"[0-9]{1,3}\.\d", p) or float(p) <= 0 for p in cells[1:]):
                raise ValueError(f"Unknown price in {title} for {cells[0]}")
            prices[cells[0]] = list(map(float, cells[1:]))
        tables[HEADINGS[title]] = prices
    if not 0 <= (today - dates[-1]).days <= 7:
        raise ValueError(f"Stale or future AIP price date {dates[-1]}")
    return [dict(date=day.isoformat(), city=city, ulp_cents_per_litre=tables["ulp"][city][i],
                 diesel_cents_per_litre=tables["diesel"][city][i])
            for i, day in enumerate(dates) for city in CITIES]


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--city", type=str.title, choices=CITIES)
    parser.add_argument("--history", action="store_true", help="return all five published dates")
    parser.add_argument("--json", action="store_true")

    def fail(code, message, retry=None):
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, provenance(URL, OWNER), retry_after=retry)))
        else:
            print(message, file=sys.stderr)
        return code

    try:
        args = parser.parse_args(argv)
    except ValueError as exc:
        return fail(2, str(exc))
    try:
        html = nzfetch.fetch_text(URL, allowed_hosts=["aip.com.au"], timeout=10, max_bytes=1_000_000)
        rows = parse_tables(html, datetime.now(ZoneInfo("Australia/Sydney")).date())
    except ZoneInfoNotFoundError:
        return fail(3, "Australia/Sydney time zone data required")
    except nzfetch.FetchError as exc:
        return fail(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}", exc.retry_after)
    except (ValueError, ET.ParseError) as exc:
        return fail(6, str(exc))

    latest = rows[-1]["date"]
    results = [r for r in rows if (args.history or r["date"] == latest)
               and (not args.city or r["city"] == args.city)]
    meta = provenance(URL, OWNER, licence="All rights reserved", latest_data=latest)
    meta.update(gst_inclusive=True, currency="AUD", price_type="average terminal gate",
                total_city_dates=len(rows), returned=len(results), paging="complete single page")
    if args.json:
        print(json.dumps(result_envelope(results, meta)))
    else:
        print(f"AIP average terminal gate prices (AU c/L incl GST) | {len(results)} of {len(rows)} city dates")
        print("Date        City           ULP  Diesel")
        for row in results:
            print(f"{row['date']}  {row['city']:10}  {row['ulp_cents_per_litre']:5.1f}  "
                  f"{row['diesel_cents_per_litre']:6.1f}")
        print(f"{URL}  retrieved {meta['retrieved_at']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
