#!/usr/bin/env python3
"""Irrigated hectares in New Zealand by region, irrigation system, farm type and land use, from Stats NZ."""
from __future__ import annotations

import argparse
import re
import sys
from typing import Any

from statsnz import (
    RELEASES_URL, ArgumentParser, Page, SourceError, Workbook, choose, clean, column_index, editions, fold, indicator, load_file, load_page, meta_for,
    number, positive, result_envelope, run,
)

COLLECTION, LAND = 4, 1906
LIST_URL = f"{RELEASES_URL}?dateFiltersID={COLLECTION}"
TITLE = r"Agricultural production statistics: Year to June 20\d\d( \(final\))?"
SYSTEMS = ["total", "flood", "spray", "micro"]
CHARTS = {"region": r"land area, by region", "farm-type": r"by dominant farm type", "land-use": r"by irrigated land use", "system": r"by irrigation system"}
MARKERS = {"S": "suppressed", "-": "nil or zero, as published"}
NOTES = ["Hectares irrigated in the year to 30 June, on farms registered for GST."]


def area(raw: Any) -> dict[str, Any]:
    value = number(raw)
    if value is not None:
        return {"hectares": value}
    mark = str(raw if raw is not None else "").strip().replace("–", "-")
    return {"hectares": None, "marker": mark or "blank", "marker_meaning": MARKERS.get(mark, "not explained by the source")}


def find_table() -> tuple[Page, Workbook, str, dict[int, dict[str, Any]], list[str]]:
    """The newest release whose workbook has the irrigation table, and the titles of newer ones that do not."""
    passed: list[str] = []
    for edition in editions(COLLECTION, TITLE)[:4]:
        page = load_page(edition.url)
        _, url = page.document(r"\.xlsx", r"territorial|farm type|revision")
        item = load_file(url)
        book = Workbook.read(item.body, url)
        for name in book.sheets:
            if "contents" in name.lower():
                continue
            rows = book.rows(name)
            if any(re.match(r"Irrigated land", str(rows.get(r, {}).get("A", "")), re.I) for r in (1, 2, 3)):
                return page, book, item.retrieved_at, rows, passed
        passed.append(edition.title)
    raise SourceError(6, "none of the last four releases has an irrigated land table", LIST_URL)


def region(args: argparse.Namespace) -> dict[str, Any]:
    page, book, retrieved, rows, passed = find_table()
    columns: dict[str, tuple[str, int | None]] = {}  # column -> (system, year or None for the change)
    heads: dict[str, str] = {}
    table: dict[str, dict[str, Any]] = {}
    skipped: list[str] = []
    for _, cells in sorted(rows.items()):
        named = {c: next((s for s in SYSTEMS if str(v).lower().startswith(s)), None) for c, v in cells.items() if c not in "AB"}
        if not heads:
            if sum(bool(s) for s in named.values()) >= 4:
                heads = {c: s for c, s in named.items() if s}
            continue
        if not columns:
            starts = sorted(heads, key=column_index)
            for column in sorted((c for c in cells if c not in "AB"), key=column_index):
                system = heads[[s for s in starts if column_index(s) <= column_index(column)][-1]]
                if isinstance(cells[column], int) and 2000 < cells[column] < 2100:
                    columns[column] = (system, cells[column])
                elif "change" in str(cells[column]).lower():
                    columns[column] = (system, None)
            continue
        label = str(cells.get("A", ""))
        if re.fullmatch(r"\d+\.?", label) or label.startswith("Symbol"):
            break
        if label and len(cells) > 1:
            table[clean(re.sub(r"\(\d+\)|^Total (?=New|North|South)", "", label))] = cells
    years = sorted({y for _, y in columns.values() if y})
    if (not years or len(table) < 18 or "New Zealand" not in table
            or any(sorted(y for s, y in columns.values() if s == system and y) != years for system in SYSTEMS)):
        raise SourceError(6, "the irrigated land table has changed or is incomplete", book.url)
    if args.year and args.year not in years:
        raise SourceError(2, f"this table has {', '.join(map(str, years))}. Use history for other years", book.url)
    names = choose(args.name, table, "region", book.url) if args.name else list(table)
    out = []
    for name in names:
        for system in [args.system] if args.system else SYSTEMS:
            areas, change = [], None
            for column, (of, year) in columns.items():
                raw = table[name].get(column)
                if of != system:
                    continue
                if year is None:
                    change = raw
                elif args.year in (None, year):
                    areas.append({"year": year, **area(raw)})
                    if areas[-1].get("marker") and areas[-1]["marker"] not in MARKERS:
                        skipped.append(f"{name}, {system}, {year}: {raw or 'blank'}")
            row = {"region": name, "system": system, "areas": areas}
            if not args.year:
                row["published_change_percent"] = number(change)
            out.append(row)
    hidden = sum(a.get("marker") == "S" for r in out for a in r["areas"])
    note = next((clean(b.get("Content")) for b in page.blocks if "revision note" in str(b.get("Title")).lower()), None)
    return result_envelope(out, meta_for(
        book.url, retrieved, f"June {years[-1]}", page=page, skipped=skipped, newest=not passed, complete=True, unit="hectares", suppressed_figures=hidden,
        newer_releases_without_irrigation=passed or None, revision_note=note,
        warnings=[f"{hidden} figures are suppressed by Stats NZ. They are null, not zero."] if hidden else [],
        notes=[*NOTES, "Rounded to the nearest 100 hectares. 2022 is a census of farms and 2024 a sample survey." if years == [2022, 2024]
               else "Rounded to the nearest 100 hectares."]))


def history(args: argparse.Namespace) -> dict[str, Any]:
    page = indicator(LAND, "Irrigated land")
    rows = page.graph(CHARTS[args.by])
    names = rows[0][1:]
    years = [int(r[0]) for r in rows[1:] if re.fullmatch(r"20\d\d", r[0])]
    if len(years) != len(rows) - 1:
        raise SourceError(6, "the irrigated land chart no longer has one row for each year", page.url)
    if args.year and args.year not in years:
        raise SourceError(2, f"this breakdown has {', '.join(map(str, years))}", page.url)
    wanted = choose(args.name, names, args.by.replace("-", " "), page.url) if args.name else names
    out, skipped = [], []
    for name in wanted:
        for row in rows[1:]:
            if args.year in (None, int(row[0])):
                got = area(row[names.index(name) + 1])
                if got["hectares"] is None:
                    skipped.append(f"{name}, {row[0]}: {got['marker']}")
                else:
                    out.append({"by": args.by, "name": name, "year": int(row[0]), **got})
    return result_envelope(out, meta_for(page.url, page.retrieved_at, f"June {max(years)}", page=page, skipped=skipped, complete=True, unit="hectares",
                                         headline=page.headline(), notes=NOTES))


def show(args: argparse.Namespace, payload: dict[str, Any]):
    for r in payload["results"]:
        if args.command == "history":
            yield f"{r['name']}, {r['year']}: {r['hectares']:,} ha"
            continue
        said = [f"{a['year']} {a['hectares']:,} ha" if a["hectares"] is not None else f"{a['year']} {a['marker_meaning']}" for a in r["areas"]]
        change = r.get("published_change_percent")
        yield f"{r['region']}, {r['system']}: {'; '.join(said)}" + (f" ({change:+}% published change)" if change is not None else "")
    for title in payload["meta"].get("newer_releases_without_irrigation", []):
        yield f"No irrigation table in the newer release: {title}"


def build() -> argparse.ArgumentParser:
    parser = ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    newest = sub.add_parser("region", help="newest hectares by region and system")
    newest.add_argument("--name", help="region, 'North Island', 'South Island' or 'New Zealand'")
    newest.add_argument("--system", choices=SYSTEMS)
    newest.set_defaults(run=region)
    past = sub.add_parser("history", help="2002, 2017 and 2022 by region, farm type, land use or system")
    past.add_argument("--by", choices=list(CHARTS), required=True)
    past.add_argument("--name", help="words from the region, farm type, use or system")
    past.set_defaults(run=history)
    for command in (newest, past):
        command.add_argument("--year", type=positive)
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(sys.argv[1:] if argv is None else argv, build, LIST_URL, show)


if __name__ == "__main__":
    raise SystemExit(main())
