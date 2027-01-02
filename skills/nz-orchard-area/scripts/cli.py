#!/usr/bin/env python3
"""Hectares of fruit, vegetables and other crops by New Zealand district and region, from Stats NZ farm surveys."""
from __future__ import annotations

import argparse
import re
import sys
from typing import Any

from statsnz import (
    RELEASES_URL, ArgumentParser, Page, SourceError, Workbook, choose, clean, column_index, cut, editions, fold, listed, load_file, load_page, meta_for,
    number, positive, result_envelope, run,
)

COLLECTION = 4
LIST_URL = f"{RELEASES_URL}?dateFiltersID={COLLECTION}"
YEARLY = r"Agricultural production statistics: Year to June 20\d\d( \(final\))?"
GROUPS = {"fruit": [(6609, 6609), (8500, 8885)], "vegetables": [(9005, 9303)], "flowers": [(9424, 9595)], "indoor": [(9752, 9999)]}
UNITS = {"hectares": "hectares", "square_metres": "square metres"}
MARKERS = {"S": "suppressed", "-": "nil or zero, as published"}
WHOLE = {"North Island": "island", "South Island": "island", "New Zealand": "country"}


def figure(raw: Any) -> dict[str, Any]:
    value = number(raw)
    if value is not None:
        return {"area": value}
    mark = str(raw if raw is not None else "").strip().replace("–", "-")
    return {"area": None, "marker": mark or "blank", "marker_meaning": MARKERS.get(mark, "not explained by the source")}


def census_book() -> tuple[Page, Workbook, str, int]:
    """The district workbook of the newest farm census. Censuses are for 2012, 2017, 2022 and so on."""
    for start in (0, 12, 24, 36):
        url = LIST_URL + (f"&start={start}" if start else "")
        found = {}
        for entry in listed(load_page(url)):
            title = re.fullmatch(r"Agricultural production statistics: Year to June (20\d[27]) \(final\)", entry.title)
            if title:
                found[int(title[1])] = entry
        if found:
            year = max(found)
            page = load_page(found[year].url)
            _, link = page.document(r"results by region.*territorial", r"counts")
            item = load_file(link)
            return page, Workbook.read(item.body, link), item.retrieved_at, year
    raise SourceError(6, "Stats NZ lists no final release for a farm census year", LIST_URL)


def table(book: Workbook, sheet: str, title: str, fewest: int) -> tuple[dict[str, tuple[int, str, str]], dict[str, dict[str, Any]]]:
    """({column: (code, crop, unit)}, {place: cells}) of one census table."""
    rows = book.rows(sheet) if sheet in book.sheets else {}
    heads = [rows.get(n, {}) for n in (4, 5, 6)]
    if [h.get("A") for h in heads] != ["Linecode", "Description", "Unit"] or title not in str(rows.get(2, {}).get("A")).lower():
        raise SourceError(6, f"{sheet} of the census workbook has changed", book.url)
    crops = {}
    for column, code in heads[0].items():
        digits = re.fullmatch(r"lc(\d{4})", str(code))
        unit = UNITS.get(str(heads[2].get(column)).lower())
        if digits and any(a <= int(digits[1]) <= b for spans in GROUPS.values() for a, b in spans):
            if not unit or not heads[1].get(column):
                raise SourceError(6, f"{sheet} has no name or a new unit for line {code}", book.url)
            crops[column] = (int(digits[1]), clean(heads[1][column]), unit)
    places = {re.sub(r"^Total ", "", clean(cells["A"])): cells for line, cells in sorted(rows.items()) if line > 6 and "A" in cells and len(cells) > 5}
    if "New Zealand" not in places or len(places) < fewest or not {8500, 8555, 8600} <= {c[0] for c in crops.values()}:
        raise SourceError(6, f"{sheet} of the census workbook is incomplete", book.url)
    return crops, places


def level_of(place: str, level: str) -> str:
    return WHOLE.get(place, level)


def bare(place: str) -> str:
    return re.sub(r" (region|district|city|territory)$", "", fold(place))


def find_places(wanted: str, tables: dict[str, tuple[Any, dict[str, Any]]], url: str) -> list[tuple[str, str]]:
    """(level, place) pairs. A bare name that is both a region and a district gives both."""
    known = [(level, place) for level, (_, places) in tables.items() for place in places]
    key = {"nz": "new zealand", "total": "new zealand"}.get(fold(wanted), fold(wanted))
    exact = [k for k in known if key and key in (fold(k[1]), bare(k[1]))]
    if not exact:
        names = choose(wanted, [p for _, p in known], "district or region", url)
        exact = [k for k in known if k[1] in names]
    seen: set[str] = set()
    return [k for k in exact if not (k[1] in WHOLE and k[1] in seen) and not seen.add(k[1])]


def census(args: argparse.Namespace) -> dict[str, Any]:
    if not args.crop and not args.place:
        raise SourceError(2, "give --crop, --place or both", LIST_URL)
    page, book, retrieved, year = census_book()
    tables = {}
    if args.place or args.level == "region":
        tables["region"] = table(book, "Table 1", "by region", 18)
    if args.place or args.level != "region":
        tables["district"] = table(book, "Table 2", "by territorial authority", 60)
    if args.level:
        tables = {args.level: tables[args.level]}
    crops = {crop: code for columns, _ in tables.values() for code, crop, _ in columns.values()}
    if args.crop:
        wanted = choose(args.crop, crops, "crop", book.url)
    else:
        wanted = [c for c, code in crops.items() if any(a <= code <= b for a, b in GROUPS[args.group])]
    where = find_places(args.place, tables, book.url) if args.place else [(lv, p) for lv, (_, places) in tables.items() for p in places]
    out, skipped, hidden = [], [], []
    for crop in wanted:
        rows = []
        for level, place in where:
            columns, places = tables[level]
            column = next((c for c, (_, name, _) in columns.items() if name == crop), None)
            if column is None:
                skipped.append(f"{crop}: missing from the {level} table")
                continue
            code, _, unit = columns[column]
            got = figure(places[place].get(column))
            if got["area"] is None and got["marker"] != "S":
                skipped.append(f"{crop}, {place}: {got['marker']}")
                continue
            rows.append({"place": place, "level": level_of(place, level), "crop": crop, "line_code": f"lc{code}", "unit": unit, **got})
        if not args.place:
            hidden += [f"{r['place']}: {crop}" for r in rows if r["area"] is None]
            rows.sort(key=lambda r: (r["level"] not in ("country", "island"), r["area"] is None, -(r["area"] or 0)))
        out += rows
    if not out and skipped:
        raise SourceError(6, f"no readable census figures: {skipped[0]}", book.url)
    shown, count = cut(out, args.limit)
    return result_envelope(shown, meta_for(
        book.url, retrieved, f"June {year}", page=page, skipped=skipped, newest=False, **count, suppressed_figures=sum(r["area"] is None for r in out),
        suppressed_places=hidden or None,
        warnings=[f"{sum(r['area'] is None for r in out)} figures are suppressed by Stats NZ. They are null, not zero."] if any(r["area"] is None for r in out) else [],
        notes=[f"Farm census for the year to 30 June {year}. Stats NZ adds small random changes to protect farms."]
        + (["This was before Cyclone Gabrielle in February 2023."] if year == 2022 else [])))


def crop_tables() -> tuple[Page, Workbook, str, list[tuple[str, dict[int, dict[str, Any]]]], list[str]]:
    passed: list[str] = []
    for edition in editions(COLLECTION, YEARLY)[:4]:
        page = load_page(edition.url)
        _, url = page.document(r"\.xlsx", r"territorial|farm type|owned")
        item = load_file(url)
        book = Workbook.read(item.body, url)
        found = []
        for name in book.sheets:
            if name.startswith("Table"):
                rows = book.rows(name)
                title = clean(re.sub(r"(\(\d+\))+$", "", str(rows.get(2, {}).get("A", ""))))
                if re.match(r"Area planted in outdoor fruit|Harvested area of outdoor vegetables", title):
                    found.append((title, rows))
        if found:
            return page, book, item.retrieved_at, found, passed
        passed.append(edition.title)
    raise SourceError(6, "none of the last four releases has crop area tables", LIST_URL)


def read_blocks(title: str, rows: dict[int, dict[str, Any]], url: str) -> list[dict[str, Any]]:
    """Rows of one crop table, which has a block of regions for each three crops."""
    out: list[dict[str, Any]] = []
    starts = [n for n, c in rows.items() if c.get("A") == "Region"]
    for start in starts:
        crops, years, units = (rows.get(start + k, {}) for k in (1, 2, 3))
        if not crops or any("hectare" not in str(units.get(c)).lower() for c in crops):
            raise SourceError(6, f"the table '{title}' has changed", url)
        columns = {c: [k for k in crops if column_index(k) <= column_index(c)][-1] for c in years}
        for line in sorted(n for n in rows if n > start + 3):
            cells = rows[line]
            label = clean(re.sub(r"^Total ", "", str(cells.get("A", ""))))
            if label == "Region" or re.fullmatch(r"\d+\.", label):
                break
            if len(cells) < 3:
                continue
            for crop_column, crop in crops.items():
                areas = [{"year": years[c], **figure(cells.get(c))} for c, k in columns.items() if k == crop_column and isinstance(years[c], int)]
                change = next((number(cells.get(c)) for c, k in columns.items() if k == crop_column and not isinstance(years[c], int)), None)
                out.append({"region": label, "level": level_of(label, "region"), "crop": clean(crop), "unit": "hectares", "areas": areas,
                            "published_change_percent": change})
    if not starts or len({r["region"] for r in out}) < 18 or any(len(r["areas"]) < 2 for r in out):
        raise SourceError(6, f"the table '{title}' has changed or is incomplete", url)
    return out


def recent(args: argparse.Namespace) -> dict[str, Any]:
    page, book, retrieved, found, passed = crop_tables()
    rows = [r for title, cells in found for r in read_blocks(title, cells, book.url)]
    if args.crop:
        names = choose(args.crop, [r["crop"] for r in rows], "crop in the yearly survey (the census command has more)", book.url)
        rows = [r for r in rows if r["crop"] in names]
    if args.region:
        names = choose({"nz": "New Zealand"}.get(fold(args.region), args.region), [r["region"] for r in rows], "region", book.url)
        rows = [r for r in rows if r["region"] in names]
    skipped = [f"{r['region']}, {r['crop']}, {a['year']}: {a['marker']}" for r in rows for a in r["areas"] if a.get("marker") and a["marker"] not in MARKERS]
    for expected in ("Area planted in outdoor fruit", "Harvested area of outdoor vegetables"):
        if not any(title.startswith(expected) for title, _ in found):
            skipped.append(f"missing table: {expected}")
    hidden = sum(a.get("marker") == "S" for r in rows for a in r["areas"])
    years = [a["year"] for a in rows[0]["areas"]]
    return result_envelope(rows, meta_for(
        book.url, retrieved, f"June {max(years)}", page=page, skipped=skipped, newest=not passed, complete=True, tables=[t for t, _ in found],
        suppressed_figures=hidden, newer_releases_without_crops=passed or None,
        warnings=[f"{hidden} figures are suppressed by Stats NZ. They are null, not zero."] if hidden else [],
        notes=["Rounded to the nearest 10 hectares." + (" 2022 is a census of farms and 2024 a sample survey." if years == [2022, 2024] else "")]))


def said(got: dict[str, Any], unit: str) -> str:
    return f"{got['area']:,} {unit}" if got["area"] is not None else got["marker_meaning"]


def show(args: argparse.Namespace, payload: dict[str, Any]):
    for r in payload["results"]:
        if args.command == "census":
            yield f"{r['place']}: {r['crop']}: {said(r, r['unit'])}"
        else:
            change = r["published_change_percent"]
            yield f"{r['region']}: {r['crop']}: " + "; ".join(f"{a['year']} {said(a, 'hectares')}" for a in r["areas"]) + (
                f" ({change:+}% published change)" if change is not None else "")
    for title in payload["meta"].get("newer_releases_without_crops", []):
        yield f"No crop table in the newer release: {title}"


def build() -> argparse.ArgumentParser:
    parser = ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    full = sub.add_parser("census", help="crop areas by district or region from the newest farm census")
    full.add_argument("--crop", help="words from the crop's name, such as apples or 'wine grapes'")
    full.add_argument("--place", help="district, city, region, island or 'New Zealand'")
    full.add_argument("--group", choices=list(GROUPS), default="fruit", help="used when no --crop is given")
    full.add_argument("--level", choices=["district", "region"], help="default: district, or both when a --place is given")
    full.add_argument("--limit", type=positive)
    full.set_defaults(run=census)
    new = sub.add_parser("recent", help="main crops by region in the newest yearly survey")
    new.add_argument("--crop")
    new.add_argument("--region")
    new.set_defaults(run=recent)
    for command in (full, new):
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(sys.argv[1:] if argv is None else argv, build, LIST_URL, show)


if __name__ == "__main__":
    raise SystemExit(main())
