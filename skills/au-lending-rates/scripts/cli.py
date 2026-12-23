#!/usr/bin/env python3
"""Read the RBA monthly housing and business lenders' interest rate table."""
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

URL = "https://www.rba.gov.au/statistics/interest-rates/"
OWNER = "Reserve Bank of Australia"
TERMS = "RBA financial data terms https://www.rba.gov.au/copyright/ and APRA third-party rights"
COLUMNS = ["Loan purpose", "Outstanding loans % per annum", "New loans % per annum"]
GROUPS = {
    "Housing (Table F6)": ["Owner-occupier", "Investment"],
    "Business (Table F7)": ["Small business", "Medium business", "Large business"],
}


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def label(node):
    return " ".join(" ".join(node.itertext()).split())


def parse_page(page, today):
    tables = re.findall(r'<table id="datatable"[^>]*>.*?</table>', page, re.S)
    if len(tables) != 1 or 'rel="next"' in page:
        raise ValueError("Missing or repeated monthly table or unexpected pagination")
    table = ET.fromstring(tables[0].replace("<br>", " ").replace("&ndash;", "–"))
    if [node.tag for node in table] != ["caption", "thead", "tbody", "tfoot"]:
        raise ValueError("Changed table structure")
    caption, head, body, foot = table
    match = re.fullmatch(r"Housing and Business Rates \[a\] ([A-Za-z]+ \d{4})", label(caption))
    if not match:
        raise ValueError("Missing lenders' rates period")
    month = datetime.strptime(match[1], "%B %Y").date()
    if month >= today.replace(day=1):
        raise ValueError("Unexpected unfinished or future reference month")
    if len(head) != 1 or [label(cell) for cell in head[0]] != COLUMNS:
        raise ValueError("Changed loan categories or interest rate units")
    if label(foot) != "a) Includes loans at variable and fixed interest rates Sources: APRA; RBA":
        raise ValueError("Unexpected lending rate scope or sources")
    records = []
    items = iter(body)
    for group, purposes in GROUPS.items():
        heading = next(items)
        if len(heading) != 1 or heading[0].tag != "th" or label(heading) != group:
            raise ValueError("Unexpected loan group")
        housing = group.startswith("Housing")
        for purpose in purposes:
            # Both housing purposes have identical sublabels. Validate their parent first.
            types = [None, "Principal-and-interest", "Interest-only"] if housing else [None]
            for repayment in types:
                row = next(items)
                if row.tag != "tr" or [cell.tag for cell in row] != ["th", "td", "td"]:
                    raise ValueError("Missing purpose or rate column")
                name, outstanding, new = map(label, row)
                if name != ("– " + repayment if repayment else purpose):
                    raise ValueError("Unexpected loan purpose or repayment type")
                if not all(re.fullmatch(r"\d{1,2}\.\d{2}", v) for v in (outstanding, new)):
                    raise ValueError("Missing or non-numeric interest rate")
                records.append(dict(table="F6" if housing else "F7", purpose=purpose, repayment_type=repayment,
                                    outstanding_percent_pa=outstanding, new_percent_pa=new))
    if next(items, None) is not None:
        raise ValueError("Unexpected additional lender rows")
    notes = dict(latest_data=month.strftime("%Y-%m"), unit="percent per annum",
                 basis="Includes variable and fixed rates. Published monthly and may lag.",
                 sources=["APRA", "RBA"], older_than_60_days=(today - month).days > 60)
    return records, notes


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("sector", choices=("housing", "business", "all"))
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    try:
        args = parser.parse_args(argv)
        page = nzfetch.fetch_text(URL, allowed_hosts={"www.rba.gov.au"}, timeout=10, max_bytes=500_000)
        rows, notes = parse_page(page, datetime.now(ZoneInfo("Australia/Sydney")).date())
        table = {"housing": "F6", "business": "F7"}.get(args.sector)
        selected = [r for r in rows if not table or r["table"] == table]
        meta = provenance(URL, OWNER, licence=TERMS)
        meta.update(**notes, returned=len(selected), total=len(rows), complete_page=True)
        return result_envelope(selected, meta)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(URL, OWNER, licence=TERMS),
                              retry_after=exc.retry_after)
    except ZoneInfoNotFoundError:
        code, message = 3, "Australia/Sydney time zone data unavailable"
    except (ValueError, StopIteration, ET.ParseError) as exc:
        code, message = 6, f"Cannot verify lenders' rates: {exc or 'incomplete table'}"
    return error_envelope(code, message, provenance(URL, OWNER, licence=TERMS))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print("APRA / RBA | {latest_data} | {returned} of {total} rows | {unit}".format(**info))
        print(info["basis"])
        if info["older_than_60_days"]:
            print("Reference month began more than 60 days ago. Current rates unknown.")
        for row in data["results"]:
            print(row["purpose"], row["repayment_type"] or "",
                  "| outstanding {outstanding_percent_pa}% | new {new_percent_pa}%".format(**row))
        print("{source_url} | retrieved {retrieved_at}".format(**info))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
