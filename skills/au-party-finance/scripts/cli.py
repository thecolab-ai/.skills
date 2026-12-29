#!/usr/bin/env python3
"""Read Australian political party annual returns for a financial year."""
import html
import unicodedata
import argparse
from collections import Counter
import csv
import io
import json
from pathlib import Path
import re
import sys
import zipfile
import zlib

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "transparency.aec.gov.au"
URL = f"https://{HOST}/Download/AllAnnualData"
OWNER = "Australian Electoral Commission"
MEMBER = "Party Returns.csv"
HEADER = ["Financial Year", "Name", "Party Group", "Total Receipts", "Total Payments",
          "Total Debts", "Total Discretionary Benefits"]
AMOUNTS = ("receipts_aud", "payments_aud", "debts_aud", "discretionary_benefits_aud")
NOTE = ("Published annual returns only. Outstanding filings and later amendments may affect coverage. "
        "Receipts include more than donations. Keep branch returns separate. Zeros are as exported. "
        "No snapshot date or independent filing count supplied.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def year(value):
    match = re.fullmatch(r"([0-9]{4})-([0-9]{2}|[0-9]{4})", value)
    if not match:
        raise ValueError("Use a financial year such as 2024-25 or 1999-2000")
    start = int(match[1])
    if not 1900 <= start < 9999 or match[2] != str(start + 1)[-len(match[2]):]:
        raise ValueError("Expected consecutive financial years")
    return start


def parse(body, skipped=None):
    if skipped is None:
        skipped = []
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        files = [member for member in archive.infolist() if member.filename == MEMBER]
        if len(files) != 1 or not 0 < files[0].file_size <= 2_000_000 or files[0].flag_bits & 1:
            raise ValueError("Missing, oversized or ambiguous AEC party returns CSV")
        with archive.open(files[0]) as source:
            raw = source.read(2_000_001)
        if len(raw) != files[0].file_size:
            raise ValueError("Invalid party returns file size")
    reader = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    if next(reader, None) != HEADER:
        raise ValueError("Unexpected party returns columns")
    periods = {}
    known_years = set()
    for number, row in enumerate(reader, 2):
        try:
            period = year(row[0]) if row else None
        except ValueError:
            period = None
        if period is not None:
            known_years.add(period)
        try:
            if (period is None or len(row) != len(HEADER) or not row[1].strip() or
                    any(not re.fullmatch("[0-9]+", amount) for amount in row[3:])):
                raise ValueError("Invalid party row")
            amounts = dict(zip(AMOUNTS, map(int, row[3:])))
        except ValueError:
            name = row[1].strip() if len(row) > 1 else ""
            skipped.append(f"row {number} ({row[0] if row else '?'}) {name or 'unnamed'}")
            continue
        periods.setdefault(period, []).append(dict(
            csv_row=number, financial_year=row[0], name=row[1], party_group=row[2].strip() or None,
            **amounts))
    if not periods:
        if skipped:
            raise ValueError("No readable annual party returns")
        return {}
    if set(range(min(periods), max(periods) + 1)) - known_years:
        raise ValueError("Gap in AEC financial years")
    return periods


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("year", help="financial year, e.g. 2024-25")
    parser.add_argument("--name", help="text in a party or branch name")
    parser.add_argument("--group", help="exact published party group")
    parser.add_argument("--json", action="store_true")
    skipped = []
    try:
        args = parser.parse_args(argv)
        try:
            target = year(re.sub(r"\s*[-‐‑‒–—―−/]\s*", "-", args.year.strip()))
        except ValueError as exc:
            raise InputError(str(exc)) from exc
        if any(s is not None and not plain(s) for s in (args.name, args.group)):
            raise InputError("Supply nonblank filter text")
        body, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={HOST}, timeout=35, max_bytes=15_000_000)
        if final.removesuffix("/") != URL:
            raise ValueError("Unexpected annual data redirect")
        periods = parse(body, skipped)
        if skipped and not periods.get(target):
            raise ValueError("Incomplete download. Requested year unknown.")
        if periods and target not in periods:
            raise InputError(f"Published years start in {min(periods)} through {max(periods)}")
        rows = periods.get(target, [])
        names = Counter(r["name"].casefold() for r in rows)
        groups = sorted({r["party_group"] for r in rows if r["party_group"]})
        selected = rows
        if rows and args.group:
            selected = [r for r in rows if r["party_group"] and
                        plain(r["party_group"]) == plain(args.group)]
            if not selected:
                if skipped:
                    raise ValueError("Incomplete download. Party group match unknown.")
                raise InputError("No matching party group in this financial year. Published groups: "
                                 + (", ".join(groups) or "none listed"))
        if args.name:
            selected = [r for r in selected if plain(args.name) in plain(r["name"])]
        if rows and not selected:
            if skipped:
                raise ValueError("Incomplete download. Party name match unknown.")
            raise InputError("No matching published party returns. Missing filings remain unknown.")
    except (ValueError, csv.Error, zipfile.BadZipFile, zlib.error, RuntimeError, EOFError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        meta = provenance(URL, OWNER)
        meta.update(skipped=skipped, skipped_count=len(skipped))
        return error_envelope(code, str(exc), meta, retry_after=getattr(exc, "retry_after", None))

    for row in selected:
        row["same_name_records_in_year"] = names[row["name"].casefold()]
    note = NOTE
    if not periods:
        note += " No returns listed in the download. Filing status and year coverage unknown."
    if skipped:
        note += " Partial results. Year and duplicate counts cover readable rows only."
    if any(row["same_name_records_in_year"] > 1 for row in selected):
        note += " Repeated names in this year. Identities and overlap unknown. Do not combine."
    meta = provenance(URL, OWNER, licence="AEC CC BY 4.0 with exclusions")
    meta.update(member=MEMBER, currency="AUD", start_date=f"{target}-07-01", end_date=f"{target+1}-06-30",
                latest_year_ending=f"{max(periods)+1}-06-30" if periods else None,
                file_rows=sum(map(len, periods.values())) + len(skipped),
                party_groups=groups, skipped=skipped, skipped_count=len(skipped),
                total=len(rows), returned=len(selected), paging_complete=not skipped, note=note)
    return result_envelope(selected, meta)


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        print(f"{OWNER} | {URL} | {MEMBER} | retrieved {m['retrieved_at']}")
        print(f"{m['start_date']} to {m['end_date']} | {m['returned']} of {m['total']} returns. "
              f"Latest year ends {m['latest_year_ending'] or 'unknown'}. {m['note']}")
        print("Published groups:", ", ".join(m["party_groups"]) or "none listed")
        for r in data["results"]:
            print(f"\nRow {r['csv_row']} | {r['name']} | group {r['party_group'] or 'unknown'}")
            print(f"AUD receipts {r['receipts_aud']:,} | payments {r['payments_aud']:,} | "
                  f"debts {r['debts_aud']:,} | discretionary benefits {r['discretionary_benefits_aud']:,}")
    if "--json" not in argv and data["meta"].get("skipped"):
        print("Skipped", data["meta"]["skipped_count"], *data["meta"]["skipped"], sep=" | ", file=sys.stderr)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
