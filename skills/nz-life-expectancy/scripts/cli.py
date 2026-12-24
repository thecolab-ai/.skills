#!/usr/bin/env python3
"""Read national 2022–2024 period life expectancy from the Stats NZ CSV."""
import argparse
import csv
import io
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import html
import unicodedata
import nzfetch  # noqa: E402

HOST = "www.stats.govt.nz"
URL = (f"https://{HOST}/assets/Uploads/National-and-subnational-period-life-tables/"
       "National-and-subnational-period-life-tables-2022-2024/Download-data/"
       "new-zealand-period-life-tables-2022-2024.csv")
RELEASE = f"https://{HOST}/information-releases/national-and-subnational-period-life-tables-2022-2024/"
PERIOD = "2022-2024"
CREDIT = "© Crown, Stats NZ, CC BY 4.0 unless otherwise stated. Filtered and reformatted."
HEADER = ["measure", "quantile", "time", "sex", "age", "value", "ethnic"]
QUANTILES = ("2.50%", "50%", "97.50%")
POPULATIONS = ("NZ total", "Maori", "nonMaori", "Pacific", "Asian", "European or Other")
SEXES = ("Female", "Male")
NOTE = ("Expected years remaining under NZ 2022–2024 mortality rates. Estimate is the median of ex, "
        "bounds are the 2.5th and 97.5th percentiles (95% credible interval for the estimate). "
        "Historical population measure only. No individual predictions. Population groups overlap.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def label(text):
    return plain(text).replace("non maori", "nonmaori")


def selection(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--age", default="0", help="CSV age label, default 0 for birth")
    parser.add_argument("--sex", choices=("female", "male"), type=str.casefold)
    parser.add_argument("--population", help="Exact national population label")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    selected = []
    for pop in POPULATIONS:
        # The terminal label differs between the total and ethnicity tables.
        last = 105 if pop == "NZ total" else 100
        if args.age != f"{last}+" and args.age not in {str(n) for n in range(last)}:
            continue
        if args.population is not None and label(args.population) != label(pop):
            continue
        for sex in SEXES:
            if not args.sex or sex.casefold() == args.sex:
                selected.append((pop, sex, args.age))
    if not selected:
        raise Invalid("No such age and population. Use NZ total (0–104 or 105+) or one of "
                      + ", ".join(POPULATIONS[1:]) + " (0–99 or 100+).")
    return selected


def estimates(text, selected):
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    if next(reader, None) != HEADER:
        raise ValueError("Missing or changed life table header")
    groups = {key: {} for key in selected}
    damaged = []
    tail_seen = False
    for line in reader:
        if len(line) != len(HEADER):
            damaged.append(reader.line_num)
            continue
        if line[2] != PERIOD:
            raise ValueError("Changed life table period")
        measure, q, _, sex, age, value, pop = line
        key = pop, sex, age
        if measure == "ex" and q == "97.50%" and key == ("European or Other", "Male", "100+"):
            tail_seen = True
        if measure != "ex" or key not in groups:
            continue
        group = groups[key]
        if q in group or not re.fullmatch(r"[0-9]{1,2}(?:\.[0-9]{1,2})?", value):
            group[q] = None
        else:
            group[q] = float(value)
    rows, skipped = [], []
    for (pop, sex, age), group in groups.items():
        item = dict(population=pop, sex=sex, age_label=age)
        if set(group) != set(QUANTILES) or None in group.values():
            skipped.append(dict(**item, reason="Missing, duplicate or invalid percentile"))
            continue
        low, middle, high = (group[q] for q in QUANTILES)
        if not 0 < low <= middle <= high:
            skipped.append(dict(**item, reason="Inconsistent credible interval"))
            continue
        rows.append(dict(**item, estimate_years=middle, lower_95_years=low, upper_95_years=high))
    return rows, skipped, damaged, tail_seen


def lookup(argv):
    meta = provenance(URL, "Stats NZ", licence=CREDIT)
    try:
        selected = selection(argv)
        raw, _, _ = nzfetch.fetch_bytes(URL, allowed_hosts={HOST}, max_bytes=2_000_000, timeout=25)
        rows, skipped, damaged, tail_seen = estimates(raw.decode("utf-8-sig"), selected)
        meta = provenance(URL, "Stats NZ", licence=CREDIT, latest_data=PERIOD)
        meta.update(release=RELEASE, total=len(selected), returned=len(rows), paging_complete=tail_seen,
                    partial=bool(skipped or damaged or not tail_seen), skipped_count=len(skipped),
                    skipped=skipped, malformed_lines=damaged, possible_truncation=not tail_seen, note=NOTE)
        if not rows:
            raise ValueError("No verifiable estimates for requested selection")
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta, retry_after=exc.retry_after)
    except (ValueError, csv.Error) as exc:
        return error_envelope(6, f"Cannot verify Stats NZ life table: {exc}", meta)


if __name__ == "__main__":
    result = lookup(sys.argv[1:])
    print(json.dumps(result, ensure_ascii=False))
    sys.exit(result.get("error", {}).get("code", 0))
