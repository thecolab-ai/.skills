#!/usr/bin/env python3
"""Read published ATO car or working from home rates by income year."""
import argparse
import html
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

BASE = ("https://www.ato.gov.au/individuals-and-families/income-deductions-offsets-and-records/"
        "deductions-you-can-claim/")
OWNER = "Australian Taxation Office"
TERMS = "ATO copyright notice https://www.ato.gov.au/about-ato/using-our-website/copyright-notice"
PAGES = {"car": ("work-related-deductions/cars-transport-and-travel/motor-vehicle-and-car-expenses/"
                 "expenses-for-a-car-you-own-or-lease/cents-per-kilometre-method"),
         "home": "working-from-home-expenses/fixed-rate-method"}
TITLES = {"car": "Cents per kilometre method", "home": "Fixed rate method"}
UNITS = {"car": "kilometre", "home": "work hour"}


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(fragment):
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", fragment)).split())


def valid_year(year):
    return re.fullmatch(r"20\d\d-\d\d", year) and (int(year[:4]) + 1) % 100 == int(year[5:])


def rates(page, method):
    block, = re.findall(r"<p>Use the rate for the income year for which you are claiming a deduction:"
                        r"(?:\s|&nbsp;)*</p>\s*<ul>(.*?)</ul>", page, re.S)
    if re.sub(r"<li>.*?</li>", "", block, flags=re.S).strip():
        raise ValueError("Unexpected content in rate list")
    items = [clean(x).replace("–", "-") for x in re.findall(r"<li>(.*?)</li>", block, re.S)]
    if method == "car" and (not items or not items.pop().startswith("for rates in earlier years, see ")):
        raise ValueError("Missing end of car rate list")
    records = {}
    for item in items:
        match = re.fullmatch(r"([0-9 -]+(?:and [0-9 -]+)?): use ([1-9][0-9]{0,2}) cents? per "
                             + UNITS[method] + r"(?: ?\.)?", item)
        if not match:
            raise ValueError("Changed rate wording or unit")
        for year in match[1].split(" and "):
            if not valid_year(year) or year in records:
                raise ValueError("Duplicate or invalid income year")
            records[year] = int(match[2])
    if len(records) < 2 or len(records) != int(max(records)[:4]) - int(min(records)[:4]) + 1:
        raise ValueError("Incomplete rate history")
    return records


def parse_page(page, method, year, today):
    stamp, = re.findall(r'data-testid="date"[^>]*>(.*?)</p>', page, re.S)
    updated = datetime.strptime(clean(stamp), "Last updated %d %B %Y").date()
    title, = re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)
    if (clean(title) != TITLES[method] or updated > today or not page.rstrip().endswith("</html>")
            or re.search(r"""rel=["']next""", page, re.I)):
        raise ValueError("Unexpected page title, date, truncation or paging")
    records = rates(page, method)
    if year not in records:
        raise InputError(f"No {method} rate on this ATO page for {year}. Listed {min(records)} to {max(records)}.")
    notes = dict(latest_data=updated.isoformat(), method=TITLES[method], listed_years=len(records),
                 latest_year=max(records), page_over_year_old=(today - updated).days > 365,
                 total=1, complete=True)
    if method == "car":
        limit, = re.findall(r"<p>You can claim a maximum of ([^<]+)</p>", page)
        if not re.fullmatch(r"[1-9]\d{0,2}(?:,\d{3})* work-related kilometres per car\.", clean(limit)):
            raise ValueError("Changed car limit")
        notes["page_limit"] = clean(limit)
    return [dict(income_year=year, cents=records[year], unit="AUD cents per " + UNITS[method])], notes


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("command", choices=PAGES)
    parser.add_argument("year", help="Australian income year YYYY-YY")
    parser.add_argument("--json", action="store_true")
    url = BASE
    try:
        args = parser.parse_args(argv)
        url = BASE + PAGES[args.command]
        year = args.year.replace("–", "-")
        if not valid_year(year):
            raise InputError("Supply the income year as YYYY-YY")
        page = nzfetch.fetch_text(url, timeout=12, max_bytes=2_000_000, allowed_hosts={"www.ato.gov.au"})
        rows, notes = parse_page(page, args.command, year, datetime.now(ZoneInfo("Australia/Sydney")).date())
        return result_envelope(rows, {**provenance(url, OWNER, licence=TERMS), **notes})
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER, licence=TERMS),
                              retry_after=exc.retry_after)
    except ZoneInfoNotFoundError:
        code, message = 3, "Australia/Sydney time zone data unavailable"
    except ValueError as exc:
        code, message = 6, f"Cannot verify ATO expense rates: {exc}"
    return error_envelope(code, message, provenance(url, OWNER, licence=TERMS))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print("ATO |", info["method"], "| {income_year} | {cents} {unit}".format(**data["results"][0]))
        if "page_limit" in info:
            print("Page maximum (undated rule)", info["page_limit"])
        if info["page_over_year_old"]:
            print("Page over a year old. Check for changes.")
        print("{source_url} | updated {latest_data} | retrieved {retrieved_at}".format(**info))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
