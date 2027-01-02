#!/usr/bin/env python3
"""Published survival rates of new New Zealand enterprises, by industry and employee count, from Stats NZ."""
from __future__ import annotations

import argparse
import re
import sys
from typing import Any

from statsnz import (
    RELEASES_URL, ArgumentParser, Page, SourceError, Workbook, cell, choose, column_index, cut, editions, fold, load_file, load_page, meta_for, number,
    positive, result_envelope, run,
)

COLLECTION = 89
LIST_URL = f"{RELEASES_URL}?dateFiltersID={COLLECTION}"
TITLE = r"New Zealand business demography statistics: At February 20\d\d"
TABLES = {"industry": r"survival rates?\b.* by industry", "size": r"survival rates?\b.* by employee count"}
NOTES = ["All figures are provisional. Stats NZ expects the largest revisions in the latest years.",
         "Percent of enterprises born in the start year that existed at every February count since. Not a failure or insolvency rate."]
NOT_APPLICABLE = {"…", "...", ".."}


def load() -> tuple[Page, Workbook, str]:
    page = load_page(editions(COLLECTION, TITLE)[0].url)
    _, url = page.document(r"\.xlsx", r"geographic units")
    item = load_file(url)
    return page, Workbook.read(item.body, url), item.retrieved_at


def survival(book: Workbook, kind: str, skipped: list[str]) -> list[dict[str, Any]]:
    """Every published cell of one survival table as a flat row."""
    names = [s for s in book.sheets if re.search(TABLES[kind], " ".join(str(v) for r in (1, 2, 3, 4) for v in book.rows(s).get(r, {}).values()), re.I)
             and "contents" not in s.lower()]
    if len(names) != 1:
        raise SourceError(6, f"expected one survival table by {kind}, found {len(names)}; the workbook has changed", book.url)
    rows = book.rows(names[0])
    years: dict[str, int] = {}
    born, out, seen = None, [], set()
    for row_number in sorted(rows):
        cells = rows[row_number]
        label = str(cells.get("A", "")).strip()
        values = {c: v for c, v in cells.items() if c != "A"}
        if not years:
            if len(values) >= 5 and all(isinstance(v, int) and 2000 < v < 2100 for v in values.values()):
                if len(set(values.values())) != len(values):
                    raise SourceError(6, "duplicate survival reference year", book.url)
                years = {c: values[c] for c in sorted(values, key=column_index)}
            continue
        block = re.fullmatch(r"Enterprise births in (20\d\d)\D*", label)
        if block:
            born = int(block.group(1))
        elif label and values and born:
            group = label.split("(")[0].strip()
            if (born, group) in seen:
                raise SourceError(6, f"{group!r} appears twice for births in {born}; the workbook has changed", book.url)
            seen.add((born, group))
            for column, year in years.items():
                raw = cells.get(column)
                value = number(raw)
                if year <= born:
                    if value is not None:
                        skipped.append(f"{group}, births in {born}, value given for {year}")
                    continue
                if value is not None and not 0 <= value <= 100:
                    skipped.append(f"{group}, births in {born}, {year}: {raw}")
                    continue
                row = {kind: group, "started": born, "year": year, "years_after": year - born, "percent": value, "provisional": True}
                if value is None:
                    row["marker"] = "not applicable" if str(raw) in NOT_APPLICABLE else str(raw or "blank")
                out.append(row)
    groups = {g for _, g in seen}
    cohorts = {b for b, _ in seen}
    if len(cohorts) < 5 or len(groups) < 6 or not any(fold(g).startswith("all ") for g in groups):
        raise SourceError(6, f"the survival table by {kind} is incomplete; the workbook has changed", book.url)
    skipped += [f"{g}, births in {b}: no row" for b in sorted(cohorts) for g in sorted(groups) if (b, g) not in seen]
    return out


def answer(args: argparse.Namespace) -> dict[str, Any]:
    kind = args.command
    page, book, retrieved = load()
    skipped: list[str] = []
    rows = survival(book, kind, skipped)
    latest = max(r["year"] for r in rows)
    for name in ("started", "year"):
        wanted, known = getattr(args, name), sorted({r[name] for r in rows})
        if wanted:
            if wanted not in known:
                raise SourceError(2, f"--{name} must be one of {', '.join(map(str, known))}", book.url)
    if args.started and args.year and args.year <= args.started:
        raise SourceError(2, "--year must be after --started", book.url)
    if args.group:
        options = [r[kind] for r in rows]
        whole = [o for o in options if fold(o).startswith("all ")]
        names = whole if fold(args.group) == "all" else choose(args.group, options, "industry" if kind == "industry" else "employee size", book.url)
        if kind == "size" and fold(args.group) != "all" and not any(fold(n) == fold(args.group) for n in names):
            raise SourceError(2, "use an employee size group from the groups command", book.url)
        rows = [r for r in rows if r[kind] in names]
    rows = [r for r in rows if args.started in (None, r["started"]) and args.year in (None, r["year"])]
    shown, counts = cut(rows, args.limit)
    return result_envelope(shown, meta_for(book.url, retrieved, f"February {latest}", page=page, skipped=skipped, **counts, unit="percent", notes=NOTES))


def groups(args: argparse.Namespace) -> dict[str, Any]:
    page, book, retrieved = load()
    skipped: list[str] = []
    out = []
    for kind in TABLES:
        rows = survival(book, kind, skipped)
        out.append({"command": kind, "groups": list(dict.fromkeys(r[kind] for r in rows)), "started": sorted({r["started"] for r in rows}),
                    "years": sorted({r["year"] for r in rows})})
    return result_envelope(out, meta_for(book.url, retrieved, f"February {max(out[0]['years'])}", page=page, skipped=skipped, complete=True))


def show(args: argparse.Namespace, payload: dict[str, Any]):
    for r in payload["results"]:
        if args.command == "groups":
            yield f"{r['command']}: {'; '.join(r['groups'])}"
            yield f"  started {r['started'][0]} to {r['started'][-1]}, counted {r['years'][0]} to {r['years'][-1]}"
        else:
            name = r[args.command] + (" employees" if args.command == "size" and r["size"][0].isdigit() else "")
            value = f"{r['percent']}%" if r["percent"] is not None else cell(None, r.get("marker"))
            yield f"{name}, started {r['started']}: {value} still operating at February {r['year']} ({r['years_after']} year{'s' if r['years_after'] > 1 else ''} after)"


def build() -> argparse.ArgumentParser:
    parser = ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    industry = sub.add_parser("industry", help="survival by broad industry")
    industry.add_argument("--name", dest="group", help="words from the industry name, or all")
    size = sub.add_parser("size", help="survival by number of employees")
    size.add_argument("--employees", dest="group", help="0, 1-5, 6-9, 10-19, 20-49, 50-99, 100+ or all")
    for command in (industry, size):
        command.add_argument("--started", type=positive, help="year of birth")
        command.add_argument("--year", type=positive, help="year looked at")
        command.add_argument("--limit", type=positive)
        command.set_defaults(run=answer)
    listing = sub.add_parser("groups", help="industries, sizes and years in the release")
    listing.set_defaults(run=groups)
    for command in (industry, size, listing):
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(sys.argv[1:] if argv is None else argv, build, LIST_URL, show)


if __name__ == "__main__":
    raise SystemExit(main())
