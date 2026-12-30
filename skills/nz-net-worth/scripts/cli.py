#!/usr/bin/env python3
"""Stats NZ individual net worth by age, June surveys from 2015 to 2024."""
import argparse
import csv
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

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
CHANGES = {("T7.01", "E2"): "median", ("T7.02", "E4"): "mean"}
PREVIOUS = dict(zip(YEARS[1:], YEARS))
NOTE = ("Individual net worth for people aged 15+, year ended 30 June in NZ. "
        "Estimates and confidence bounds in thousands of NZ dollars. "
        "Historical survey estimates with sampling uncertainty. Total includes all age groups. "
        "Changes are published percentages since the previous survey, with uncertainty in percentage points.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def age_group(value):
    text = plain(value)
    if text in ("75 +", "75 and over", "75 years and over", "75 or older"):
        return "75+"
    return re.sub(r"^([0-9]{2}) (?:to )?([0-9]{2})$", r"\1-\2", text).title()


def selection(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--year", choices=YEARS, default="2024")
    parser.add_argument("--age-group", choices=AGES.values(), type=age_group)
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


def change_values(fields):
    estimate, error, low, high, flag = fields
    if flag.strip() or not all(re.fullmatch(r"-?[0-9]{1,6}(?:\.[0-9]+)?", n) for n in fields[:4]):
        return None
    if float(error) < 0 or not float(low) <= float(estimate) <= float(high):
        return None
    return dict(percent=float(estimate), sampling_error_pp=float(error),
                lower_ci_percent=float(low), upper_ci_percent=float(high))


def estimates(text, args):
    # This release has one numeric/code record per physical line. A broken
    # quote must not consume later estimates or the end-of-file marker.
    lines = iter(text.splitlines())
    if next(csv.reader([next(lines, "")], strict=True)) != HEADER:
        raise ValueError("Missing or changed net worth header")
    found, changes, damaged = {}, {}, []
    tail_seen = False
    number = 1
    for number, raw in enumerate(lines, 2):
        try:
            line = next(csv.reader([raw], strict=True))
        except csv.Error:
            # Only recover the unquoted identifiers, never the malformed values.
            line = raw.split(",", 5)[:5]
        malformed = len(line) != len(HEADER) or "\ufffd" in raw
        if malformed:
            damaged.append(number)
            if len(line) < 5:
                continue
        table, asset, age, year, code = line[:5]
        if not malformed and line[:5] == ["T11.02", "W400", "D5", "2024", "E4"]:
            tail_seen = True
        pair = table, code
        measure = MEASURES.get(pair) or CHANGES.get(pair)
        if asset != "W999" or not measure:
            continue
        if age not in AGES or year not in YEARS:
            if not malformed:
                damaged.append(number)
            continue
        key = year, age, measure
        target, parse = (changes, change_values) if pair in CHANGES else (found, values)
        target[key] = None if malformed or key in target else parse(line[5:])
    if number == 1:
        raise ValueError("Net worth CSV contains only the header")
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
                if args.year in PREVIOUS:
                    data["change_from_previous"] = changes.get((args.year, age, measure))
                rows.append(dict(**item, **data))
    return rows, skipped, damaged, tail_seen


def lookup(argv):
    meta = provenance(URL, "Stats NZ", licence=CREDIT)
    try:
        args = selection(argv)
        raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={HOST}, max_bytes=2_000_000, timeout=25)
        if final.partition("#")[0].removesuffix("/") != URL:
            raise ValueError("Unexpected net worth download redirect")
        rows, skipped, damaged, complete = estimates(raw.decode("utf-8-sig", "replace"), args)
        missing_changes = [dict(age_group=r["age_group"], measure=r["measure"])
                           for r in rows if args.year in PREVIOUS and r["change_from_previous"] is None]
        meta = provenance(URL, "Stats NZ", licence=CREDIT, latest_data=f"{args.year}-06-30")
        meta.update(release=RELEASE, total=len(rows) + len(skipped), returned=len(rows),
                    paging_complete=complete, possible_truncation=not complete,
                    partial=bool(skipped or damaged or missing_changes or not complete), skipped_count=len(skipped),
                    previous_survey_year=PREVIOUS.get(args.year), malformed_line_count=len(damaged),
                    skipped_change_count=len(missing_changes), skipped_changes=missing_changes,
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
