#!/usr/bin/env python3
"""Read IPEA expenses by CSV electorate or surname for one reporting quarter."""
import argparse
from collections import Counter
import csv
from datetime import datetime
from decimal import Decimal
import io
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://data.gov.au/data/"
INDEX = ROOT + "organization/ipea"
OWNER = "Independent Parliamentary Expenses Authority"
LICENCE = "CC BY 3.0 Australia"
LIMIT = 25_000_000
PERIODS = ("1 January to 31 March", "1 April to 30 June", "1 July to 30 September", "1 October to 31 December")
NOTE = ("AUD excluding GST and PAYG withholding. Office expenses include staff costs and late invoices. "
        "Only matching CSV rows count. Labels can differ from the website and include former members. "
        "Separate repayments and adjustments files excluded. Missing categories unknown.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def period(key):
    if not re.fullmatch(r"20\d\dQ[1-4]", key) or key < "2022Q3":
        raise InputError("Use a published calendar quarter from 2022Q3, for example 2026Q3")
    year, q = key[:4], int(key[-1])
    start = f"{year}-{q * 3 - 2:02d}-01"
    end = f"{year}-{3 * q:02d}-{31 if q in (1, 4) else 30}"
    return f"{year}Q0{q}", start, end, f"{PERIODS[q - 1]} {year}"


def resource(data, label, quarter):
    package = data["result"]
    if (data["success"] is not True or package["organization"]["name"] != "ipea"
            or package["state"] != "active"
            or package["license_title"] != "Creative Commons Attribution 3.0 Australia"):
        raise ValueError("Check IPEA dataset publisher, availability and licence")
    rows = [r for r in package["resources"] if r["name"].strip() == label + " expenses"]
    if len(rows) != 1:
        raise ValueError("Expected one expenses CSV for the selected period")
    row, = rows
    path = r"dataset/[a-f0-9-]{36}/resource/[a-f0-9-]{36}/download/" + quarter.lower() + r"_dataextract\.csv"
    if (row["format"] not in ("CSV", ".CSV") or row["state"] != "active" or not 0 < row["size"] <= LIMIT
            or not re.fullmatch(re.escape(ROOT) + path, row["url"])):
        raise ValueError("Unexpected expenses file or size")
    datetime.fromisoformat(row["last_modified"])
    return row


def follows(previous, current):
    # The published 2025Q3 extract jumps from 4089 to 4091.
    return (current == f"{int(previous) + 1:020d}"
            or (previous, current) == ("00000000002509004089", "00000000002509004091"))


def aggregate(body, quarter, start, end, field, query):
    reader = csv.DictReader(io.StringIO(body.decode("utf-8-sig"), newline=""), strict=True)
    fields = reader.fieldnames or []
    required = {"UniqueId", "ReportingPeriodId", "ReportingPeriodStartDate", "ReportingPeriodEndDate",
                "OfficeCode", "FullNameWithTitle", "Role", "Electorate", "Surname", "HighLevelCategory", "Amount"}
    if not required.issubset(fields) or len(set(fields)) != len(fields):
        raise ValueError("Unexpected IPEA headings")
    groups = {}
    skipped = []
    affected = set()
    total = matched = 0
    previous = "0" * 10 + end[2:4] + end[5:7] + "000000"
    for total, row in enumerate(reader, 1):
        if (None in row or None in row.values() or not follows(previous, row["UniqueId"])
                or row["ReportingPeriodId"] != quarter or row["ReportingPeriodStartDate"] != start
                or row["ReportingPeriodEndDate"] != end):
            raise ValueError("Incomplete, reordered or wrong-period IPEA data")
        previous = row["UniqueId"]
        office, role, name, category = (row[k].strip() for k in
                                        ("OfficeCode", "Role", "FullNameWithTitle", "HighLevelCategory"))
        valid = office and name and category and re.fullmatch(r"-?\d{1,15}\.\d\d", row["Amount"])
        if not valid:
            skipped.append(row["UniqueId"])
        if row[field].strip().casefold() != query.casefold():
            continue
        matched += 1
        role = role or "Unknown"
        key = (office, role)
        if not valid:
            affected.add(key)
            if not office:
                continue
        if key not in groups:
            groups[key] = dict(office_code=office, role=role, names=[], electorates=[], records=0, categories=Counter())
        item = groups[key]
        for k, value in (("names", name), ("electorates", row["Electorate"].strip() or None)):
            if value != "" and value not in item[k]:
                item[k].append(value)
        item["records"] += 1
        if valid:
            item["categories"][category] += Decimal(row["Amount"])
    if not total:
        raise ValueError("Empty expenses extract")
    if not matched:
        raise InputError(f"No matching {field} label in this quarter. Expenditure unknown")
    if not groups:
        raise ValueError("No matching rows with an office code. Expenditure unknown")
    results = []
    for key in sorted(groups):
        item = groups[key]
        categories = item.pop("categories")
        # A matching row without an office could belong to any office in its role.
        if key in affected or ("", item["role"]) in affected:
            item["total_aud"] = None
            categories.clear()
        else:
            item["total_aud"] = str(sum(categories.values()))
        item["by_category_aud"] = {k: str(v) for k, v in sorted(categories.items())}
        results.append(item)
    return dict(source_records=total, matched_records=matched, partial=bool(skipped),
                skipped_records=len(skipped), skipped_ids=skipped), results


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("quarter", type=str.upper, help="calendar quarter from 2022Q3")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--electorate")
    group.add_argument("--surname")
    parser.add_argument("--json", action="store_true")
    url = INDEX
    try:
        args = parser.parse_args(argv)
        field = "Electorate" if args.electorate is not None else "Surname"
        query = getattr(args, field.lower()).strip()
        if not query:
            raise InputError("Supply the exact CSV label")
        quarter, start, end, label = period(args.quarter)
        slug = "current-and-former-parliamentarians-expenditure-" + label.lower().replace(" ", "-")
        url = ROOT + "api/3/action/package_show?id=" + slug
        opts = dict(allowed_hosts={"data.gov.au"}, timeout=25)
        record = resource(nzfetch.fetch_json(url, max_bytes=150_000, **opts), label, quarter)
        url = record["url"]
        body, _, _ = nzfetch.fetch_bytes(url, max_bytes=LIMIT, **opts)
        if len(body) != record["size"]:
            raise ValueError("Expenses download does not match the published byte count")
        counts, rows = aggregate(body, quarter, start, end, field, query)
    except (ValueError, LookupError, TypeError, AttributeError, csv.Error, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), provenance(url, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))
    meta = provenance(url, OWNER, licence=LICENCE, latest_data=end)
    meta.update(quarter=quarter, period_start=start, latest_data_meaning="Reporting period end, calendar date",
                dataset=ROOT + "dataset/" + slug, resource_modified=record["last_modified"],
                filter_field=field, filter_value=query, returned=len(rows), paging_complete=True, note=NOTE, **counts)
    return result_envelope(rows, meta)


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{OWNER} | {LICENCE} | {meta['source_url']}")
        print(f"{meta['period_start']} to {meta['latest_data']} | retrieved {meta['retrieved_at']}")
        print(f"{meta['filter_field']} {meta['filter_value']} | {meta['matched_records']} of "
              f"{meta['source_records']} rows | {meta['returned']} office/role groups")
        print(NOTE)
        if meta["partial"]:
            print(f"Partial extract | {meta['skipped_records']} rows excluded from sums | "
                  f"UniqueId: {', '.join(meta['skipped_ids'])}")
        for r in data["results"]:
            print(f"{r['office_code']} | {', '.join(r['names']) or 'Unknown'} | {r['role']} | "
                  f"{r['records']} rows | AUD {r['total_aud'] or 'unknown'}")
            for label, amount in r["by_category_aud"].items():
                print(f"  {label}: {amount}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
