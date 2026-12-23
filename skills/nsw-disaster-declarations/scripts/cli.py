#!/usr/bin/env python3
"""Read NSW Reconstruction Authority declarations from one financial year's table."""
import argparse
import json
import re
import sys
from datetime import date, datetime
from html import unescape
from pathlib import Path
from zoneinfo import ZoneInfo

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

SOURCE = ("https://www.nsw.gov.au/departments-and-agencies/nsw-reconstruction-authority/"
          "recovery/natural-disaster-declarations")
PUBLISHER = "NSW Reconstruction Authority"
ZONE = ZoneInfo("Australia/Sydney")
CREDIT = "© State of New South Wales. For current information go to www.nsw.gov.au. CC BY 4.0, reformatted."
NOTICE = ("One financial year's published table only. Areas are source text. "
          "Assistance is as listed for the declaration. Current availability and eligibility are unknown.")
HEADERS = ["AGRN", "Disaster types", "Name of disaster", "Local Government Area", "Assistance available"]


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def lines(markup):
    parts = re.split(r"<(?:br\s*/?|/li|/p)>", markup)
    return [s for part in parts if (s := " ".join(unescape(re.sub(r"<[^>]*>", "", part)).split()))]


def parse(page, year, today):
    if ("</html>" not in page or "\ufffd" in page or re.search(r'rel=["\x27]next', page, re.I)
            or page.count("<table") != 1):
        raise ValueError("Missing, paged or changed NSW declarations table")
    title, = re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)
    if lines(title) != [f"Natural disaster declarations from financial year {year}"]:
        raise ValueError("Unexpected reporting year")
    modified, = re.findall(r'<meta name="dcterms.modified" content="(\d{4}-\d{2}-\d{2})"', page)
    stamp = date.fromisoformat(modified)
    if stamp > today or stamp < date(int(year[:4]), 7, 1):
        raise ValueError("Invalid declarations page date")
    table, = re.findall(r"<table\b[^>]*>(.*?)</table>", page, re.S)
    if re.search(r"(?:rowspan|colspan)=", table):
        raise ValueError("Merged declaration cells")
    header, *body = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    if (not body or len(body) + 1 != table.count("<tr")
            or [" ".join(lines(cell)) for cell in re.findall(r"<th>(.*?)</th>", header, re.S)] != HEADERS):
        raise ValueError("Empty or changed NSW table")
    rows = []
    for row in body:
        cells = [lines(cell) for cell in re.findall(r"<t[hd]>(.*?)</t[hd]>", row, re.S)]
        if (len(cells) != 5 or not all(cells) or row.count("<td") != 4 or row.count("<th") != 1
                or not row.strip().startswith("<th>")):
            raise ValueError("Missing or unexpected declaration field")
        reference, kind, event, areas, assistance = cells
        label = " ".join(reference)
        # One 2025-26 row transposes the middle two letters.
        if not re.fullmatch(r"AGRN [1-9]\d{3,}", label) and (year, label) != ("2025-26", "ARGN 1272"):
            raise ValueError("Unexpected declaration reference")
        rows.append(dict(agrn=label.split()[1], source_reference=label, disaster_type=" ".join(kind),
                         name=" ".join(event), lga_text="\n".join(areas), assistance_lines=assistance))
    if len({r["agrn"] for r in rows}) != len(rows):
        raise ValueError("Duplicate declaration reference")
    return modified, rows


def financial_year(start):
    return f"{start}-{(start+1) % 100:02d}"


def lookup(argv):
    today = datetime.now(ZONE).date()
    current = today.year if today.month >= 7 else today.year - 1
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--year", choices=[financial_year(y) for y in range(2025, current+1)],
                        default=financial_year(current), help="NSW financial year (defaults to current)")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--lga", help="substring in published LGA text")
    group.add_argument("--agrn", help="exact reference number, digits only")
    parser.add_argument("--json", action="store_true")
    url = SOURCE
    try:
        args = parser.parse_args(argv)
        if args.lga is not None and not args.lga.strip():
            raise InputError("Supply non-empty LGA text")
        if args.agrn is not None and not re.fullmatch("[1-9][0-9]{3,}", args.agrn):
            raise InputError("Use the numeric AGRN")
        url += "/fy-" + args.year
        page = nzfetch.fetch_text(url, allowed_hosts={"www.nsw.gov.au"}, timeout=12, max_bytes=1500000)
        modified, rows = parse(page, args.year, today)
        selected = rows
        if args.lga:
            selected = [r for r in rows if args.lga.strip().casefold() in r["lga_text"].casefold()]
        if args.agrn:
            selected = [r for r in rows if args.agrn == r["agrn"]]
        if not selected:
            raise InputError(f"No matching reference or area text on the {args.year} page. Other years unknown.")
        meta = provenance(url, PUBLISHER, licence="CC BY 4.0 with exceptions", latest_data=modified)
        meta.update(financial_year=args.year, time_zone=ZONE.key, total=len(rows), returned=len(selected),
                    paging_complete=True, attribution=CREDIT, warning=NOTICE)
        return result_envelope(selected, meta)
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        prefix = {4: "network error: ", 5: "network error: ", 6: "Check NSW declarations page: "}.get(code, "")
        return error_envelope(code, prefix + str(exc), provenance(url, PUBLISHER, licence="CC BY 4.0 with exceptions"),
                              retry_after=getattr(exc, "retry_after", None))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"NSW FY {meta['financial_year']} | {meta['returned']} of {meta['total']} declarations in one table")
        print(f"Page updated {meta['latest_data']} NSW | retrieved {meta['retrieved_at']} | {meta['source_url']}")
        print(CREDIT, NOTICE, sep="\n")
        for r in data["results"]:
            print(f"\n{r['source_reference']} | {r['disaster_type']} | {r['name']}")
            print("LGA text | " + r["lga_text"].replace("\n", " / "))
            print(*r["assistance_lines"], sep="\n")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
