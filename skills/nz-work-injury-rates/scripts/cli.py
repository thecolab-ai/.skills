#!/usr/bin/env python3
"""Work-related injury claim rates and numbers in New Zealand by year, from Stats NZ using ACC data."""
from __future__ import annotations

import argparse
import re
import sys
from typing import Any

from statsnz import (
    RELEASES_URL, ArgumentParser, Page, SourceError, Workbook, cell, choose, clean, column_index, editions, load_file, load_page, meta_for, number,
    positive, result_envelope, run,
)

COLLECTION = 63
LIST_URL = f"{RELEASES_URL}?dateFiltersID={COLLECTION}"
TITLE = r"Injury statistics\W+work-related claims: 20\d\d"
TABLES = {"summary": r"claims for work-related injuries", "claims": r"number of claims for work-related injuries",
          "rates": r"incidence rates for work-related injury claims"}
GROUPS = {"sex": "sex", "age": "age group", "region": "geographic region", "employment": "employment status", "occupation": "occupation",
          "injury": "type of injury", "industry": "industry"}
RATE = "claims per 1,000 full-time equivalent workers"
NOTES = {
    "rates": ["Claims accepted by ACC, by calendar year of injury. A rate counts claims, not people or severity."],
    "claims": ["Thousands of claims accepted by ACC, by calendar year of injury, rounded to the nearest hundred. 0 means fewer than 50, not none."],
    "summary": ["Fatal claims are not a full count of deaths at work, are randomly rounded to base 3, and take up to two years to settle."],
}


def plain(value: Any) -> str:
    """A label without its footnote numbers."""
    return clean(re.sub(r"\((\d+(,\s*\d+)*)\)", "", str(value or "")))


def table(book: Workbook, kind: str) -> tuple[dict[str, tuple[int, bool]], list[tuple[int, str, dict[str, Any]]]]:
    """({column: (year, provisional)}, [(label level 0-2, label, cells)]) of one trends table, notes left out."""
    names = [s for s in book.sheets if re.fullmatch(TABLES[kind], plain(book.rows(s).get(3, {}).get("A")), re.I)]
    if len(names) != 1:
        raise SourceError(6, f"expected one trends table titled {TABLES[kind]!r}, found {len(names)}; the workbook has changed", book.url)
    years: dict[str, tuple[int, bool]] = {}
    body = []
    for _, cells in sorted(book.rows(names[0]).items()):
        heads = {c: re.fullmatch(r"(20\d\d)\s*(\(P\))?", plain(v)) for c, v in cells.items() if c not in "ABC" or kind == "summary"}
        heads = {c: m for c, m in heads.items() if m}
        if not years:
            if len(heads) >= 10:
                years = {c: (int(heads[c][1]), bool(heads[c][2])) for c in sorted(heads, key=column_index)}
            continue
        if isinstance(cells.get("A"), int):
            break  # numbered footnotes follow the data
        for level, column in enumerate("ABC"):
            if cells.get(column) not in (None, "") and column not in years:
                body.append((level, str(cells[column]), cells))
                break
    if not years or len(body) < 5:
        raise SourceError(6, f"the {kind} table has no readable years or rows; the workbook has changed", book.url)
    return years, body


def load() -> tuple[Page, Workbook, str]:
    page = load_page(editions(COLLECTION, TITLE)[0].url)
    _, url = page.document(r"trends tables")
    item = load_file(url)
    return page, Workbook.read(item.body, url), item.retrieved_at


def wanted_years(args: argparse.Namespace, years: dict[str, tuple[int, bool]], url: str) -> list[str]:
    known = [y for y, _ in years.values()]
    for asked in (args.year, args.start):
        if asked and asked not in known:
            raise SourceError(2, f"years run from {known[0]} to {known[-1]}", url)
    if args.year and args.start:
        raise SourceError(2, "use --year or --from, not both", url)
    first = args.start or args.year or known[-5]
    last = args.year or known[-1]
    return [c for c, (y, _) in years.items() if first <= y <= last][::-1]


def answer(args: argparse.Namespace) -> dict[str, Any]:
    kind = args.command
    page, book, retrieved = load()
    years, body = table(book, kind)
    ordered = [year for year, _ in years.values()]
    if ordered != list(range(ordered[0], ordered[-1] + 1)) or not page.title.endswith(str(ordered[-1])):
        raise SourceError(6, "injury table years are inconsistent with the release", book.url)
    columns = wanted_years(args, years, book.url)
    skipped: list[str] = []
    picked: list[tuple[dict[str, Any], str, dict[str, Any]]] = []  # (labels, unit, cells)
    if kind == "summary":
        for _, label, cells in body:
            unit = ("thousand" if "(000)" in label else RATE if "ncidence rate" in label else "percent" if "percentage" in label else "claims")
            picked.append(({"measure": plain(label.replace("(000)", ""))}, unit, cells))
        warn_break = True
    else:
        unit = RATE if kind == "rates" else "thousand claims"
        section = parent = None
        found: dict[str, list[tuple[int, str, str | None, dict[str, Any]]]] = {}
        for level, raw, cells in body:
            label = plain(raw)
            if not any(c in cells for c in years):
                match = next((g for g, start in GROUPS.items() if label.lower().startswith(start)), None)
                section, parent = (match, None) if match else (section, label)
                continue
            if label == "Total" and section is None:
                found["total"] = [(0, label, None, cells)]
            elif section is None:
                skipped.append(label)
            else:
                found.setdefault(section, []).append((level, label, parent if level else None, cells))
                if level == 0:
                    parent = label
        if args.by not in found:
            if args.by in GROUPS and kind == "rates" and args.by in ("occupation", "injury"):
                raise SourceError(2, f"Stats NZ publishes no rate by {args.by}. Use the claims command for numbers", book.url)
            raise SourceError(6, f"the {kind} table has no {args.by} section; the workbook has changed", book.url)
        rows = found[args.by]
        if args.name:
            names = choose(args.name, [r[1] for r in rows], args.by, book.url)
            rows = [r for r in rows if r[1] in names]
        for _, label, above, cells in rows:
            picked.append(({"group": args.by, "name": label, **({"part_of": above} if above else {})}, unit, cells))
        warn_break = kind == "rates"
    out = []
    for labels, unit, cells in picked:
        for column in columns:
            year, provisional = years[column]
            value, raw = number(cells.get(column)), cells.get(column)
            if value is None and raw not in ("..", "…", "...", None):
                skipped.append(f"{' '.join(str(v) for v in labels.values())}, {year}: {raw}")
                continue
            row = {**labels, "year": year, "value": value, "unit": unit, "provisional": provisional}
            if value is None:
                row["marker"] = ".." if raw else "blank"
            out.append(row)
    shown = [years[c][0] for c in columns]
    warnings = []
    if warn_break and min(shown) < 2016 <= max(shown):
        warnings.append("The survey behind worker numbers changed in 2016, so rates for 2016 onwards are not directly comparable with earlier years.")
    notes = list(NOTES[kind])
    if getattr(args, "by", None) == "industry":
        notes.append("Fewer claims have an unspecified industry since 2011, so part of a change over time can come from better coding.")
    missing = sum(r["value"] is None for r in out)
    if missing:
        warnings.append(f"{missing} figures are not available from Stats NZ and are null, not zero.")
    return result_envelope(out, meta_for(book.url, retrieved, str(max(y for y, _ in years.values())), page=page, skipped=skipped, complete=True,
                                         source_data="Accident Compensation Corporation claims", warnings=warnings, notes=notes))


def show(args: argparse.Namespace, payload: dict[str, Any]):
    for r in payload["results"]:
        name = r.get("measure") or (f"{r['part_of']}: {r['name']}" if r.get("part_of") else r["name"])
        yield f"{name}, {r['year']}{' (provisional)' if r['provisional'] else ''}: {cell(r['value'], 'not available')}" + (f" {r['unit']}" if r["value"] is not None else "")


def build() -> argparse.ArgumentParser:
    parser = ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    rates = sub.add_parser("rates", help="claims per 1,000 full-time equivalent workers")
    claims = sub.add_parser("claims", help="number of claims, in thousands")
    for command in (rates, claims):
        command.add_argument("--by", choices=["total", *GROUPS], required=True)
        command.add_argument("--name", help="words from a group's name")
    summary = sub.add_parser("summary", help="national figures, with entitlement and fatal claims")
    for command in (rates, claims, summary):
        command.add_argument("--year", type=positive)
        command.add_argument("--from", dest="start", type=positive, metavar="YEAR", help="that year onwards (default the last five)")
        command.add_argument("--json", action="store_true", help="machine-readable output")
        command.set_defaults(run=answer)
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(sys.argv[1:] if argv is None else argv, build, LIST_URL, show)


if __name__ == "__main__":
    raise SystemExit(main())
