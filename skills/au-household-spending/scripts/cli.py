#!/usr/bin/env python3
"""Read the latest ABS household spending movements by state and category."""
import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

URL = ("https://www.abs.gov.au/statistics/economy/finance/"
       "monthly-household-spending-indicator/latest-release")
OWNER = "Australian Bureau of Statistics"
TERMS = "ABS CC BY 4.0 https://www.abs.gov.au/website-privacy-copyright-and-disclaimer#copyright-and-creative-commons"
STATES = "NSW Vic Qld SA WA Tas NT ACT".split()
CODES = [name.upper() for name in STATES] + ["AU"]
CATEGORIES = ["Food", "Alcoholic beverages and tobacco", "Clothing and footwear",
              "Furnishings and household equipment", "Health", "Transport", "Recreation and culture",
              "Hotels, cafes and restaurants", "Miscellaneous goods and services", "Total"]
CHANGE = ", percentage change from previous month, current price, seasonally adjusted"


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def table(page, caption, headings, names):
    fragments = re.findall(r"<table\b[^>]*>\s*<caption>" + re.escape(caption) + r"</caption>.*?</table>", page, re.S)
    if len(fragments) != 1 or "<!" in fragments[0]:
        raise ValueError(f"Expected one table for {caption}")
    root = ET.fromstring(fragments[0].replace("&nbsp;", " "))
    if [node.tag for node in root] != ["caption", "thead", "tbody"]:
        raise ValueError("Unexpected table sections")
    body = []
    for section, expected in zip(root[1:], (headings, names)):
        if len(section) != len(expected):
            raise ValueError("Unexpected number of rows")
        for row, label in zip(section, expected):
            header = section.tag == "thead"
            if row.tag != "tr" or any(len(c) or c.tag != ("th" if header or not j else "td")
                                      for j, c in enumerate(row)):
                raise ValueError("Unexpected table cell")
            values = [" ".join((c.text or "").split()) for c in row]
            if header:
                if values != label:
                    raise ValueError("Unexpected column labels or periods")
            elif len(values) != len(headings[-1]) or values[0] != label:
                raise ValueError("Changed row or width")
            else:
                body.append(values[1:])
    return body


def parse_page(page, today):
    period, = re.findall(r'Reference period</div><div class="field__item">([^<]+)</div>', page)
    released, = re.findall(r'Released</div><div class="field__item">\s*([\d/]+)</div>', page)
    released = datetime.strptime(released, "%d/%m/%Y").date()
    schedule = re.findall(r"Next Release ([^<]+)", page)
    next_release = min(datetime.strptime(d, "%d/%m/%Y").date() for d in schedule)
    month = datetime.strptime(period, "%B %Y").date()
    if (month.strftime("%Y-%m") >= released.strftime("%Y-%m") or released > today or next_release <= released
            or "pager__item--next" in page or 'rel="next"' in page):
        raise ValueError("Unexpected release dates or paging")
    previous = (month - timedelta(days=1)).replace(day=1)
    earlier = previous - timedelta(days=1)
    months = [["", *(d.strftime("%b-%Y") + " (%)" for d in (earlier, previous, month))]]
    national = table(page, "Household spending" + CHANGE, months, CATEGORIES)
    states = table(page, "State and territory household spending" + CHANGE, months, STATES)
    matrix = table(page, "State household spending by category" + CHANGE + " (%)",
                   [["", "NSW", "Vic.", "Qld", "SA", "WA", "Tas.", "NT", "ACT"]], CATEGORIES)
    periods = [f"{start:%b-%Y} to {month:%b-%Y} (% change)"
               for start in [previous, month.replace(year=month.year-1)]]
    headline = table(page, "Household spending at current prices",
                     [["", f"{month:%b-%y} ($ millions)", *periods]], ["Seasonally Adjusted", "Trend"])
    if national[-1][-1] != headline[0][1] or matrix[-1] != [state[-1] for state in states]:
        raise ValueError("Inconsistent monthly changes across tables")
    rows = []
    for i, code in enumerate(CODES):
        values = [r[-1] for r in national] if code == "AU" else [r[i] for r in matrix]
        if not all(re.fullmatch(r"-?\d{1,3}\.\d", v) for v in values):
            raise ValueError(f"Unknown spending change for {code}")
        rows.append(dict(area=code, monthly_change_pct=dict(zip(CATEGORIES, values, strict=True))))
    return rows, dict(latest_data=month.strftime("%Y-%m"), previous_month=previous.strftime("%Y-%m"),
                      released=released.isoformat(), next_release=next_release.isoformat(),
                      release_due=today >= next_release, basis="Current prices, seasonally adjusted")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--state", type=str.upper, choices=CODES, help="state, territory or AU for national")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        page = nzfetch.fetch_text(URL, timeout=10, max_bytes=1_500_000, allowed_hosts={"www.abs.gov.au"})
        rows, notes = parse_page(page, datetime.now(ZoneInfo("Australia/Sydney")).date())
        selected = [r for r in rows if not args.state or args.state == r["area"]]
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
        code, message = 6, f"Cannot verify ABS spending data: {exc}"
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
        print("ABS household spending | released {released} | next release {next_release}".format(**info))
        if info["release_due"]:
            print("New release due. Current figures unknown.")
        print("{basis} | {previous_month} to {latest_data} | {returned} of {total} areas".format(**info))
        for row in result["results"]:
            print(row["area"])
            for category, value in row["monthly_change_pct"].items():
                print(f"  {category} {value}%")
        print("{source_url} | retrieved {retrieved_at}".format(**info))
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
