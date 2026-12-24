#!/usr/bin/env python3
"""Read the latest ABS original full-time adult earnings by state or industry."""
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

URL = ("https://www.abs.gov.au/statistics/labour/earnings-and-working-conditions/"
       "average-weekly-earnings-australia/latest-release")
OWNER = "Australian Bureau of Statistics"
TERMS = "ABS CC BY 4.0 https://www.abs.gov.au/website-privacy-copyright-and-disclaimer#copyright-and-creative-commons"
STATES = {"NSW": "New South Wales", "VIC": "Victoria", "QLD": "Queensland", "SA": "South Australia",
          "WA": "Western Australia", "TAS": "Tasmania", "NT": "Northern Territory",
          "ACT": "Australian Capital Territory"}
STATES["AU"] = "Australia"
STATE_LABELS = ["NSW", "Vic.", "Qld", "SA", "WA", "Tas.", "NT", "ACT", "Aust."]
INDUSTRIES = [
    "Mining", "Manufacturing", "Electricity, gas, water & waste services", "Construction",
    "Wholesale trade", "Retail trade", "Accommodation & food services", "Transport, postal & warehousing",
    "Information media & telecommunications", "Financial & insurance services", "Rental, hiring & real estate services",
    "Professional, scientific & technical services", "Administrative & support services",
    "Public administration & safety", "Education & training", "Health care & social assistance",
    "Arts & recreation services", "Other services", "Total all industries",
]
MEASURE = "Average weekly ordinary time earnings, full-time adults"


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def table(page, kind):
    caption = f"{MEASURE} by {kind}, original"
    headings = ["Industry" if kind == "industry" else "", "Persons ($)", "Males ($)", "Females ($)"]
    names = INDUSTRIES if kind == "industry" else STATE_LABELS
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
        if len(values) != len(headings):
            raise ValueError("Unexpected number of columns")
        cells.append(values)
    if cells[0] != headings or [row[0] for row in cells[1:]] != list(names):
        raise ValueError(f"Unexpected headers or rows for {caption}")
    return [row[1:] for row in cells[1:]]


def parse_page(page, kind, today):
    period, = re.findall(r'Reference period</div><div class="field__item">([^<]+)</div>', page)
    released, = re.findall(r'Released</div><div class="field__item">\s*([\d/]+)</div>', page)
    scheduled = re.findall(r"Next Release (\d{2}/\d{2}/\d{4})", page)
    released = datetime.strptime(released, "%d/%m/%Y").date()
    next_release = min(datetime.strptime(s, "%d/%m/%Y").date() for s in scheduled)
    month = datetime.strptime(period, "%B %Y").date()
    if (month.strftime("%Y-%m") >= released.strftime("%Y-%m") or released > today or next_release <= released
            or "pager__item--next" in page or 'rel="next"' in page):
        raise ValueError("Unexpected release dates or paging")
    if month.month not in (5, 11) or (released - month).days > 150 or (next_release - released).days > 230:
        raise ValueError("Unexpected six-monthly release interval")
    states = table(page, "state")
    industries = table(page, "industry")
    if states[-1] != industries[-1]:
        raise ValueError("Inconsistent national estimates")
    for values in states + industries:
        if not all(re.fullmatch(r"[1-9][0-9]{0,2}(?:,[0-9]{3})*\.[0-9]{2}", v) for v in values):
            raise ValueError("Missing or invalid AUD amount")
    labels = [dict(code=k, state=v) for k, v in STATES.items()] if kind == "state" else [
        dict(industry=v) for v in INDUSTRIES]
    rows = []
    for label, amounts in zip(labels, states if kind == "state" else industries, strict=True):
        persons, males, females = [v.replace(",", "") for v in amounts]
        rows.append(dict(**label, persons=persons, males=males, females=females))
    notes = dict(latest_data=month.strftime("%Y-%m"), released=released.isoformat(),
                 next_release=next_release.isoformat(), release_due=today >= next_release,
                 measure=MEASURE, basis="Original", unit="AUD per week", breakdown=kind)
    return rows, notes


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("breakdown", choices=("state", "industry"))
    parser.add_argument("--match", help="exact state code or industry substring")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        state = args.breakdown == "state"
        query = args.match.strip() if args.match is not None else None
        if query == "" or (query and state and query.upper() not in STATES):
            raise InputError("Supply an industry term or a state code including AU for national")
        page = nzfetch.fetch_text(URL, timeout=10, max_bytes=1_500_000, allowed_hosts={"www.abs.gov.au"})
        rows, notes = parse_page(page, args.breakdown, datetime.now(ZoneInfo("Australia/Sydney")).date())
        selected = rows
        if query:
            selected = ([r for r in rows if query.upper() == r["code"]] if state else
                        [r for r in rows if query.casefold() in r["industry"].casefold()])
            if not selected:
                raise InputError("No matching industry. Omit --match for the published list.")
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
        code, message = 6, f"Cannot verify ABS earnings data: {exc}"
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
        print("{measure} | {unit} | {returned} of {total} rows by {breakdown}".format(**info))
        for row in result["results"]:
            print(row.get("state") or row["industry"],
                  "| persons {persons} | males {males} | females {females}".format(**row))
        print("{source_url} | retrieved {retrieved_at}".format(**info))
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
