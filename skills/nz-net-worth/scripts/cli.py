#!/usr/bin/env python3
"""Stats NZ individual net worth by age, June surveys from 2015 to 2024."""
import argparse
import csv
import io
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.stats.govt.nz"
SLUG = "household-net-worth-statistics-year-ended-june-2024"
URL = (f"https://{HOST}/assets/Uploads/Household-net-worth-statistics/"
       f"Household-net-worth-statistics-Year-ended-June-2024/Download-data/{SLUG}.csv")
RELEASE = f"https://{HOST}/information-releases/{SLUG}/"
CREDIT = "© Crown, Stats NZ, CC BY 4.0 unless otherwise stated. Filtered and reformatted."
HEADER = "Table,AsCode,Demcode,Year,EstCode,Estimate,SE,LowerCIB,UpperCIB,Flag".split(",")
YEARS = ("2015", "2018", "2021", "2024")
AGES = {"A15": "15-24", "A25": "25-34", "A35": "35-44", "A45": "45-54",
        "A55": "55-64", "A65": "65-74", "A75": "75+", "A99": "Total"}
MEASURES = {("T7.01", "E1"): "median", ("T7.02", "E3"): "mean"}
NOTE = ("Individual net worth for people aged 15+, year ended 30 June in NZ. "
        "Estimates and confidence bounds in thousands of NZ dollars. "
        "Historical survey estimates with sampling uncertainty. Total includes all age groups.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def selection(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--year", choices=YEARS, default="2024")
    parser.add_argument("--age-group", choices=AGES.values(), type=str.title)
    parser.add_argument("--json", action="store_true")
    return parser.parse_args(argv)


def values(fields):
    estimate, error, low, high, flag = fields
    if flag.strip() or not all(re.fullmatch(r"[0-9]{1,6}", n) for n in (estimate, low, high)):
        return None
    if not re.fullmatch(r"[0-9]{1,3}(?:\.[0-9]+)?", error) or not int(low) <= int(estimate) <= int(high):
        return None
    return dict(estimate_nzd_thousands=int(estimate), relative_sampling_error_percent=float(error),
                lower_ci_nzd_thousands=int(low), upper_ci_nzd_thousands=int(high))


def estimates(text, args):
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    if next(reader, None) != HEADER:
        raise ValueError("Missing or changed net worth header")
    found, damaged = {}, []
    tail_seen = False
    for line in reader:
        if len(line) != len(HEADER):
            damaged.append(reader.line_num)
            continue
        table, asset, age, year, code = line[:5]
        if line[:5] == ["T11.02", "W400", "D5", "2024", "E4"]:
            tail_seen = True
        measure = MEASURES.get((table, code))
        if asset != "W999" or not measure:
            continue
        if age not in AGES or year not in YEARS:
            damaged.append(reader.line_num)
            continue
        key = year, age, measure
        found[key] = None if key in found else values(line[5:])
    rows, skipped = [], []
    for age, label in AGES.items():
        if args.age_group and args.age_group != label:
            continue
        for measure in MEASURES.values():
            item = dict(age_group=label, measure=measure, year_ended=f"{args.year}-06-30")
            data = found.get((args.year, age, measure))
            if data is None:
                skipped.append(dict(**item, reason="Missing, duplicate, flagged or invalid estimate"))
            else:
                rows.append(dict(**item, **data))
    return rows, skipped, damaged, tail_seen


def lookup(argv):
    meta = provenance(URL, "Stats NZ", licence=CREDIT)
    try:
        args = selection(argv)
        raw, _, _ = nzfetch.fetch_bytes(URL, allowed_hosts={HOST}, max_bytes=2_000_000, timeout=25)
        rows, skipped, damaged, complete = estimates(raw.decode("utf-8-sig"), args)
        meta = provenance(URL, "Stats NZ", licence=CREDIT, latest_data=f"{args.year}-06-30")
        meta.update(release=RELEASE, total=len(rows) + len(skipped), returned=len(rows),
                    paging_complete=complete, possible_truncation=not complete,
                    partial=bool(skipped or damaged or not complete), skipped_count=len(skipped),
                    skipped=skipped, malformed_lines=damaged, revised=args.year == "2021", note=NOTE)
        if not rows:
            raise ValueError("No verifiable estimates for requested selection")
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta, retry_after=exc.retry_after)
    except (ValueError, csv.Error) as exc:
        return error_envelope(6, f"Cannot verify Stats NZ net worth: {exc}", meta)


if __name__ == "__main__":
    result = lookup(sys.argv[1:])
    print(json.dumps(result, ensure_ascii=False))
    sys.exit(result.get("error", {}).get("code", 0))
