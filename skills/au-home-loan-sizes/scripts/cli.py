#!/usr/bin/env python3
"""Read quarterly ABS average dwelling loan sizes by state."""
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

URL = "https://www.abs.gov.au/statistics/economy/finance/lending-indicators/latest-release"
OWNER = "Australian Bureau of Statistics"
TERMS = "ABS CC BY 4.0 https://www.abs.gov.au/website-privacy-copyright-and-disclaimer#copyright-and-creative-commons"
STATES = {"NSW": "New South Wales", "VIC": "Victoria", "QLD": "Queensland", "SA": "South Australia",
          "WA": "Western Australia", "TAS": "Tasmania", "NT": "Northern Territory",
          "ACT": "Australian Capital Territory"}
STATES["AU"] = "Australia"
LABELS = ["Australia", "NSW", "Vic", "Qld", "SA", "WA", "Tas", "NT", "ACT"]
TYPES = {"owner": "owner occupier", "investor": "investor"}


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def table(page, kind, month):
    caption = f"Average loan sizes for {TYPES[kind]} dwellings, original, by state"
    headings = [""] + [f"{label} ('000)" for label in LABELS]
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
    if cells[0] != headings or len(cells) < 3:
        raise ValueError(f"Unexpected headers or missing quarters for {caption}")
    history = {}
    previous = None
    for label, *values in cells[1:]:
        quarter = datetime.strptime(label, "%b-%y").date()
        if quarter.month % 3 or (previous and not 89 <= (quarter - previous).days <= 92):
            raise ValueError("Expected consecutive quarters")
        if not all(re.fullmatch(r"[1-9][0-9]{0,2}(?:,?[0-9]{3})?\.[0-9]", v) for v in values):
            raise ValueError("Missing or invalid amount")
        previous = quarter
        history[quarter.strftime("%Y-%m")] = [v.replace(",", "") for v in values]
    if previous != month:
        raise ValueError("Last quarter does not match the release")
    return history


def parse_page(page, kind, today):
    period, = re.findall(r'Reference period</div><div class="field__item">([^<]+)</div>', page)
    released, = re.findall(r'Released</div><div class="field__item">\s*([\d/]+)</div>', page)
    scheduled = re.findall(r"Next Release (\d{2}/\d{2}/\d{4})", page)
    released = datetime.strptime(released, "%d/%m/%Y").date()
    next_release = min(datetime.strptime(s, "%d/%m/%Y").date() for s in scheduled)
    month = datetime.strptime(period, "%B Quarter %Y").date()
    if (month.strftime("%Y-%m") >= released.strftime("%Y-%m") or released > today or next_release <= released
            or "pager__item--next" in page or 'rel="next"' in page):
        raise ValueError("Unexpected release dates or paging")
    if (released - month).days > 120 or (next_release - released).days > 130:
        raise ValueError("Unexpected quarterly release interval")
    history = table(page, kind, month)
    notes = dict(latest_data=month.strftime("%Y-%m"), released=released.isoformat(),
                 next_release=next_release.isoformat(), release_due=today >= next_release,
                 first_quarter=next(iter(history)), borrower=TYPES[kind], basis="Original",
                 measure="Average dwelling loan size", unit="thousand AUD")
    return history, notes


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("borrower", choices=TYPES)
    parser.add_argument("--state", choices=STATES, type=str.upper, help="AU for national")
    parser.add_argument("--quarter", help="YYYY-MM ending month, default latest on page")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.quarter is not None and not re.fullmatch(r"20[0-9]{2}-(03|06|09|12)", args.quarter):
            raise InputError("Use YYYY-MM with a quarter end month (03, 06, 09, 12)")
        page = nzfetch.fetch_text(URL, timeout=10, max_bytes=1_500_000, allowed_hosts={"www.abs.gov.au"})
        history, notes = parse_page(page, args.borrower, datetime.now(ZoneInfo("Australia/Sydney")).date())
        quarter = args.quarter or notes["latest_data"]
        if quarter not in history:
            raise InputError("Quarter outside published range {first_quarter} to {latest_data}".format(**notes))
        rows = []
        for label, amount in zip(LABELS, history[quarter], strict=True):
            code = "AU" if label == "Australia" else label.upper()
            if args.state is None or args.state == code:
                rows.append(dict(code=code, state=STATES[code], average=amount))
        return result_envelope(rows, dict(provenance(URL, OWNER, licence=TERMS), **notes, quarter=quarter,
                                          returned=len(rows), total=len(LABELS), complete_page=True))
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(URL, OWNER, licence=TERMS),
                              retry_after=exc.retry_after)
    except ZoneInfoNotFoundError:
        code, message = 3, "Australia/Sydney time zone data unavailable"
    except (ValueError, ET.ParseError) as exc:
        code, message = 6, f"Cannot verify ABS loan sizes: {exc}"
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
        print("ABS | {basis} | latest {latest_data} | released {released} | next release {next_release}".format(**info))
        if info["release_due"]:
            print("New release due. Current figures unknown.")
        print("{measure} | {borrower} | {quarter} | {unit} | {returned} of {total} rows".format(**info))
        for row in result["results"]:
            print(row["state"], row["average"])
        print("{source_url} | retrieved {retrieved_at}".format(**info))
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
