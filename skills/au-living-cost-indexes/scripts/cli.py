#!/usr/bin/env python3
"""Read quarterly and annual ABS Living Cost Index changes for five household types."""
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

URL = "https://www.abs.gov.au/statistics/economy/price-indexes-and-inflation/selected-living-cost-indexes-australia/latest-release"
OWNER = "Australian Bureau of Statistics"
TERMS = "ABS CC BY 4.0 https://www.abs.gov.au/website-privacy-copyright-and-disclaimer#copyright-and-creative-commons"
GROUPS = {"pblci": "Pensioner and beneficiary LCI (PBLCI)", "employee": "Employee LCI",
          "age-pensioner": "Age pensioner LCI", "other-transfer": "Other government transfer recipient LCI",
          "self-funded": "Self-funded retiree LCI"}
PREFIX = "Selected Living Cost Indexes (LCIs) by household type, Australia, "


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def table(page, kind, headings):
    caption = PREFIX + kind + " movement (%)"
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
    if [h.casefold() for h in cells[0]] != [h.casefold() for h in headings] or len(cells) < 3:
        raise ValueError(f"Unexpected headers or missing quarters for {caption}")
    return cells[1:]


def series(page, kind, month):
    headings = [""] + [label + " (%)" for label in GROUPS.values()]
    history = {}
    previous = None
    for label, *values in table(page, kind, headings):
        quarter = datetime.strptime(label, "%b-%y").date()
        if quarter.month % 3 or (previous and not 89 <= (quarter - previous).days <= 92):
            raise ValueError("Expected consecutive quarters")
        if not all(re.fullmatch(r"-?[0-9]{1,2}\.[0-9]", v) for v in values):
            raise ValueError("Missing or invalid movement")
        previous = quarter
        history[quarter.strftime("%Y-%m")] = values
    if previous != month:
        raise ValueError("Last quarter does not match the release")
    return history


def parse_page(page, today):
    period, = re.findall(r'Reference period</div><div class="field__item">([^<]+)</div>', page)
    released, = re.findall(r'Released</div><div class="field__item">\s*([\d/]+)</div>', page)
    scheduled = re.findall(r"Next release</span> (\d{1,2}/\d{2}/\d{4})", page)
    released = datetime.strptime(released, "%d/%m/%Y").date()
    next_release = min(datetime.strptime(s, "%d/%m/%Y").date() for s in scheduled)
    month = datetime.strptime(period, "%B %Y").date()
    if (month.strftime("%Y-%m") >= released.strftime("%Y-%m") or released > today or next_release <= released
            or "pager__item--next" in page or 'rel="next"' in page):
        raise ValueError("Unexpected release dates or paging")
    if (released - month).days > 120 or (next_release - released).days > 130:
        raise ValueError("Unexpected quarterly release interval")
    quarterly = series(page, "quarterly", month)
    annual = series(page, "annual", month)
    latest = month.strftime("%Y-%m")
    summary = table(page, "quarterly and annual", ["", "Change from previous quarter (%)", "Annual change (%)"])
    if quarterly.keys() != annual.keys() or summary != [
            [label, q, a] for label, q, a in zip(GROUPS.values(), quarterly[latest], annual[latest], strict=True)]:
        raise ValueError("Inconsistent ABS history or summary")
    notes = dict(latest_data=latest, released=released.isoformat(), first_quarter=next(iter(quarterly)),
                 next_release=next_release.isoformat(), release_due=today >= next_release,
                 measure="Selected Living Cost Indexes, Australia", unit="percent change")
    return quarterly, annual, notes


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--group", choices=GROUPS, help="Omit for all five household groups")
    parser.add_argument("--quarter", help="YYYY-MM ending month, default latest on page")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.quarter is not None and not re.fullmatch(r"20[0-9]{2}-(03|06|09|12)", args.quarter):
            raise InputError("Use YYYY-MM with a quarter end month (03, 06, 09, 12)")
        page = nzfetch.fetch_text(URL, timeout=10, max_bytes=1_500_000, allowed_hosts={"www.abs.gov.au"})
        quarterly, annual, notes = parse_page(page, datetime.now(ZoneInfo("Australia/Sydney")).date())
        quarter = args.quarter or notes["latest_data"]
        if quarter not in quarterly:
            raise InputError("Quarter outside published range {first_quarter} to {latest_data}".format(**notes))
        rows = []
        for key, q, a in zip(GROUPS, quarterly[quarter], annual[quarter], strict=True):
            if args.group is None or args.group == key:
                rows.append(dict(group=key, index=GROUPS[key], quarterly_change=q, annual_change=a))
        return result_envelope(rows, dict(provenance(URL, OWNER, licence=TERMS), **notes, quarter=quarter,
                                          returned=len(rows), total=len(GROUPS), complete_page=True))
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(URL, OWNER, licence=TERMS),
                              retry_after=exc.retry_after)
    except ZoneInfoNotFoundError:
        code, message = 3, "Australia/Sydney time zone data unavailable"
    except (ValueError, ET.ParseError) as exc:
        code, message = 6, f"Cannot verify ABS living cost movements: {exc}"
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
        print("ABS | latest {latest_data} | released {released} | next release {next_release}".format(**info))
        if info["release_due"]:
            print("New release due. Current figures unknown.")
        print("{measure} | {quarter} | {unit} | {returned} of {total} rows".format(**info))
        for row in result["results"]:
            print("{index} | quarterly {quarterly_change}% | annual {annual_change}%".format(**row))
        print("{source_url} | retrieved {retrieved_at}".format(**info))
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
