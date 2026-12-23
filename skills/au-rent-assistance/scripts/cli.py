#!/usr/bin/env python3
"""Read Services Australia's fortnightly Rent Assistance tables."""
import argparse
from datetime import date, datetime
from decimal import Decimal
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.servicesaustralia.gov.au"
URL = f"https://{HOST}/how-much-rent-assistance-you-can-get?context=22206"
OWNER = "Services Australia"
CREDIT = "© Commonwealth of Australia, Services Australia. CC BY 4.0 for covered material"
HEADINGS = {"support": "Rates when paid with income support payments and ABSTUDY",
            "ftb": "Rates when paid with Family Tax Benefit"}
COLUMNS = ["If you’re", "Your fortnightly rent is more than",
           "To get the maximum payment your fortnightly rent is at least",
           "The maximum fortnightly payment is"]
SEPARATED = "one of a couple separated due to illness, partner in respite care or prison"
EXPECTED = {"support": ["single", "single, sharer", "couple, combined", SEPARATED,
                        "one of a couple temporarily separated"],
            "ftb": [f"{person}, with {count} children"
                    for person in ("single", "a couple", SEPARATED + ", or temporarily separated")
                    for count in ("1 or 2", "3 or more")]}
ADJUSTMENT = "We update Rent Assistance rates on 20 March and 20 September each year."
NOTICE = ("Published maximums only. Special rules apply to single sharers and board and lodging. "
          "The actual payment depends on circumstances.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def cell_text(cell):
    return " ".join("".join(cell.itertext()).split())


def cells(row, tag):
    if row.tag != "tr" or len(row) != 4 or any(cell.tag != tag or "colspan" in cell.attrib
                                               or "rowspan" in cell.attrib for cell in row):
        raise ValueError("Unexpected Rent Assistance table layout")
    return [cell_text(cell) for cell in row]


def amounts(values):
    if not all(re.fullmatch(r"\$[1-9]\d*\.\d{2}", v) for v in values):
        raise ValueError("Invalid rent or payment")
    minimum, full, maximum = (Decimal(v[1:]) for v in values)
    # Verify the published 75c rule within half a cent of rounding.
    if abs((full - minimum) * Decimal("0.75") - maximum) > Decimal("0.005"):
        raise ValueError("Inconsistent rent thresholds")
    return dict(rent_more_than=values[0], rent_at_least_for_maximum=values[1], maximum_payment=values[2])


def rates(section, schedule):
    intro, table = section.split("<table ")
    if not intro.startswith(HEADINGS[schedule] + "</h2>"):
        raise ValueError("Changed Rent Assistance heading")
    root = ET.fromstring("<table " + table.strip())
    if ([e.tag for e in root] != ["thead", "tbody"] or len(root[0]) != 1
            or cells(root[0][0], "th") != COLUMNS
            or any(t.tag not in ("table", "thead", "tbody", "tr", "th", "td") for t in root.iter())):
        raise ValueError("Changed Rent Assistance columns")
    results, skipped = [], []
    labels = [cell_text(r[0]) if len(r) else None for r in root[1]]
    for i, row in enumerate(root[1], 1):
        try:
            label, *values = cells(row, "td")
            if label not in EXPECTED[schedule] or labels.count(label) != 1:
                raise ValueError("Unrecognised or repeated situation")
            results.append(dict(schedule=schedule, heading=HEADINGS[schedule], situation=label, **amounts(values)))
        except ValueError:
            skipped.append(f"{schedule} row {i}")
    missing = [s for s in EXPECTED[schedule] if s not in {r["situation"] for r in results}]
    return results, skipped, missing


def parse(page, today):
    if ("For every $1 of rent you pay above this amount, you’ll get 75c." not in page
            or "</html>" not in page or ADJUSTMENT not in page or page.count("<table ") != 2
            or re.search(r"""rel=['"]next|load more|\ufffd""", page, re.I)):
        raise ValueError("Incomplete or unexpected Rent Assistance page")
    stamp, = re.findall(r"Page last updated: (\d{1,2} \w+ \d{4})\.", page)
    modified, = re.findall(r'"dateModified": "([^"]+)"', page)
    updated = datetime.strptime(stamp, "%d %B %Y").date()
    adjustment = max(d for d in (date(today.year-1, 9, 20), date(today.year, 3, 20),
                                 date(today.year, 9, 20)) if d <= today)
    if updated != datetime.strptime(modified, "%Y-%m-%dT%H:%M:%S%z").date() or not adjustment <= updated <= today:
        raise ValueError("Page date inconsistent or older than the latest scheduled adjustment")
    _, support, ftb, _ = re.split(r'<h2 id="a[123]">', page)
    rows, skipped, missing = [], [], {}
    for key, section in (("support", support), ("ftb", ftb)):
        try:
            good, bad, unknown = rates(section, key)
            rows.extend(good)
            skipped.extend(bad)
        except (ValueError, ET.ParseError):
            skipped.append(key + " table")
            unknown = EXPECTED[key]
        if unknown:
            missing[key] = unknown
    return rows, skipped, missing, updated.isoformat()


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--schedule", choices=HEADINGS)
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        page = nzfetch.fetch_text(URL, allowed_hosts={HOST}, timeout=15, max_bytes=700_000)
        rows, skipped, missing, updated = parse(page, datetime.now(ZoneInfo("Australia/Sydney")).date())
        selected = [r for r in rows if not args.schedule or r["schedule"] == args.schedule]
        if not selected:
            raise ValueError("No verifiable rates in requested tables")
        meta = provenance(URL, OWNER, licence=CREDIT, latest_data=updated)
        meta.update(currency="AUD", period="Per fortnight", readable=len(rows), returned=len(selected),
                    paging_complete=True, adjustment=ADJUSTMENT, notice=NOTICE, partial=bool(skipped or missing),
                    skipped=skipped, skipped_count=len(skipped), missing_situations=missing)
        return result_envelope(selected, meta)
    except (ValueError, ET.ParseError, ZoneInfoNotFoundError, nzfetch.FetchError) as exc:
        code = 6
        if isinstance(exc, Invalid):
            code = 2
        elif isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        prefix = {4: "network error: ", 5: "network error: ", 6: "Cannot verify Rent Assistance tables: "}
        return error_envelope(code, prefix.get(code, "") + str(exc), provenance(URL, OWNER, licence=CREDIT),
                              retry_after=getattr(exc, "retry_after", None))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(CREDIT, URL)
        print("Page updated {latest_data} | retrieved {retrieved_at} | {returned} of {readable} readable".format(**m))
        print("AUD per fortnight.", NOTICE)
        if m["partial"]:
            print("PARTIAL. Skipped", m["skipped"], "Unknown situations", m["missing_situations"])
        for row in data["results"]:
            print("{heading} | {situation} | rent more than {rent_more_than} | rent at least "
                  "{rent_at_least_for_maximum} for maximum | maximum payment {maximum_payment}".format(**row))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
