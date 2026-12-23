#!/usr/bin/env python3
"""Read the latest ABS labour force tables by state, territory and basis."""
import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

URL = ("https://www.abs.gov.au/statistics/labour/employment-and-unemployment/"
       "labour-force-australia/latest-release")
OWNER = "Australian Bureau of Statistics"
TERMS = "ABS CC BY 4.0 https://www.abs.gov.au/website-privacy-copyright-and-disclaimer#copyright-and-creative-commons"
STATES = {"NSW": "New South Wales", "VIC": "Victoria", "QLD": "Queensland", "SA": "South Australia",
          "WA": "Western Australia", "TAS": "Tasmania", "NT": "Northern Territory",
          "ACT": "Australian Capital Territory"}
STATES["AU"] = "Australia"
BASIS = {"trend": "Trend", "adjusted": "Seasonally adjusted"}
MEASURES = {
    "Employed people": "employed_people",
    "Employment to population ratio": "employment_to_population_ratio",
    "Unemployment rate": "unemployment_rate",
    "Underemployment rate": "underemployment_rate",
    "Participation rate": "participation_rate",
}


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def table(page, caption, headings, names):
    # Select by exact caption and verify both axes before assigning any units.
    fragments = re.findall(r"<table\b[^>]*>\s*<caption>" + re.escape(caption) + r"</caption>.*?</table>", page, re.S)
    if len(fragments) != 1 or "<!" in fragments[0]:
        raise ValueError(f"Expected one table for {caption}")
    root = ET.fromstring(fragments[0].replace("&nbsp;", " "))
    if [node.tag for node in root] != ["caption", "thead", "tbody"] or len(root[1]) != 1:
        raise ValueError("Unexpected table sections")
    cells = []
    for i, row in enumerate([root[1][0], *root[2]]):
        if row.tag != "tr" or any((len(c) and c.tag == "td") or c.tag != ("th" if not i or not j else "td")
                                   for j, c in enumerate(row)):
            raise ValueError("Unexpected table cell")
        values = [" ".join("".join(c.itertext()).split()) for c in row]
        if len(values) != len(headings) + 1:
            raise ValueError("Unexpected number of columns")
        cells.append(values)
    if cells[0] != ["", *headings] or [row[0] for row in cells[1:]] != list(names):
        raise ValueError(f"Unexpected headers or rows for {caption}")
    return [row[1:] for row in cells[1:]]


def measure(label, value, change):
    if label == "Employed people":
        if not re.fullmatch(r"[1-9]\d{0,2}(?:,\d{3})+", value) or not re.fullmatch(r"-?\d+\.\d%", change):
            raise ValueError("Invalid employment count or change")
        return int(value.replace(",", "")), change
    if (not re.fullmatch(r"\d+\.\d%", value) or float(value[:-1]) > 100
            or not re.fullmatch(r"-?\d+\.\d pts", change)):
        raise ValueError(f"Invalid rate or change for {label}")
    return value, change


def parse_page(page, basis, today):
    period, = re.findall(r'Reference period</div><div class="field__item">([^<]+)</div>', page)
    released, = re.findall(r'Released</div><div class="field__item">\s*([\d/]+)</div>', page)
    scheduled = re.findall(r"Next Release (\d{2}/\d{2}/\d{4})", page)
    released = datetime.strptime(released, "%d/%m/%Y").date()
    next_release = min(datetime.strptime(s, "%d/%m/%Y").date() for s in scheduled)
    month = datetime.strptime(period, "%B %Y").date()
    if (month.strftime("%Y-%m") >= released.strftime("%Y-%m") or released > today or next_release <= released
            or "pager__item--next" in page or 'rel="next"' in page):
        raise ValueError("Unexpected release dates or paging")
    adjusted = basis == "adjusted"
    codes = [k for k in STATES if not adjusted or k not in ("NT", "ACT")]
    headers = [STATES[k] for k in codes]
    if adjusted:
        if "Seasonally adjusted estimates for NT and ACT are not available" not in page:
            raise ValueError("Changed coverage for NT or ACT")
        headers.append("")  # The adjusted table has a blank column after Australia.
    names = [name + suffix for name in MEASURES for suffix in ("", " - monthly change")]
    data = table(page, f"{period} - {BASIS[basis]}", headers, names)
    if adjusted and any(row[-1] for row in data):
        raise ValueError("Unexpected data after Australia")
    rows = []
    for i, code in enumerate(codes):
        row = dict(code=code, area=STATES[code])
        for j, (label, key) in enumerate(MEASURES.items()):
            value, change = measure(label, data[2*j][i], data[2*j+1][i])
            row[key] = value
            row[key + "_monthly_change"] = change
        rows.append(row)
    notes = dict(latest_data=month.strftime("%Y-%m"), released=released.isoformat(),
                 next_release=next_release.isoformat(), release_due=today >= next_release,
                 basis=BASIS[basis], scope="National and six states. NT and ACT unavailable." if adjusted
                 else "National, six states and two territories.")
    return rows, notes


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("basis", choices=BASIS)
    parser.add_argument("--state", choices=STATES, type=str.upper, help="state, territory or AU for national")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.basis == "adjusted" and args.state in ("NT", "ACT"):
            raise InputError("ABS only supplies trend figures for NT and ACT in this release")
        page = nzfetch.fetch_text(URL, timeout=10, max_bytes=1_500_000, allowed_hosts={"www.abs.gov.au"})
        rows, notes = parse_page(page, args.basis, datetime.now(ZoneInfo("Australia/Sydney")).date())
        selected = [r for r in rows if not args.state or args.state == r["code"]]
        return result_envelope(selected, dict(provenance(URL, OWNER, licence=TERMS), **notes,
                                              returned=len(selected), total=len(rows), complete_page=True))
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(URL, OWNER, licence=TERMS),
                              retry_after=exc.retry_after)
    except ZoneInfoNotFoundError:
        code, message = 3, "Australia/Sydney time zone data unavailable"
    except (ValueError, ET.ParseError) as exc:
        code, message = 6, f"Cannot verify ABS labour force data: {exc}"
    return error_envelope(code, message, provenance(URL, OWNER, licence=TERMS))


def main(argv):
    result = lookup(argv)
    error = result.get("error")
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
        if "retry_after" in error:
            print("Retry-After", error["retry_after"], file=sys.stderr)
    else:
        info = result["meta"]
        print("ABS | {basis} | {latest_data} | released {released} | next release {next_release}".format(**info))
        if info["release_due"]:
            print("New release due. Current figures unknown.")
        print("{returned} of {total} areas. {scope}".format(**info))
        for row in result["results"]:
            print(row["area"])
            for name, key in MEASURES.items():
                print(f"  {name} {row[key]} | monthly change {row[key + '_monthly_change']}")
        print("{source_url} | retrieved {retrieved_at}".format(**info))
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
