#!/usr/bin/env python3
"""Overseas visitor arrivals to New Zealand by origin, purpose and airport, from the monthly Stats NZ workbook."""
from __future__ import annotations

import argparse
import re
import sys
from calendar import month_abbr, month_name
from typing import Any, NamedTuple

from statsnz import (
    RELEASES_URL, ArgumentParser, Edition, Page, SourceError, Workbook, choose, clean, fold, listed, load_file, load_page, meta_for, number,
    result_envelope, run,
)

COLLECTION = 379
LIST_URL = f"{RELEASES_URL}?dateFiltersID={COLLECTION}"
MONTHS = [m.lower() for m in month_name]
DETAILS = {"purpose": "Travel purpose", "age": "Age group", "stay": "Length of stay", "port": "New Zealand port", "flight": "Closest port of flight",
           "citizenship": "Citizenship"}
SHORT = {"nsw": "New South Wales", "qld": "Queensland", "vic": "Victoria", "wa": "Western Australia", "sa": "South Australia", "act": "Australian Capital Territory",
         "us": "United States of America", "usa": "United States of America", "america": "United States of America", "uk": "United Kingdom",
         "south korea": "Republic of Korea", "korea": "Republic of Korea", "china": "People's Republic of China"}
NOTE = "Arrivals, not people: each visit by an overseas resident staying less than 12 months is counted."
SAMPLED = "State and province figures come from a sample of arrival cards, so small numbers are rough."


class Release(NamedTuple):
    page: Page
    book: Workbook
    retrieved: str
    month: int
    year: int
    newest: bool


class Table(NamedTuple):
    number: int
    kind: str       # "characteristics" or "residence"
    place: str      # "" for visitors from everywhere
    yearly: bool


def month_arg(text: str) -> tuple[int, int]:
    found = re.fullmatch(r"(20\d\d)-(0[1-9]|1[0-2])", text)
    if not found:
        raise argparse.ArgumentTypeError("use YYYY-MM, such as 2026-10")
    return int(found[1]), int(found[2])


def named_month(title: str) -> tuple[int, int] | None:
    found = re.fullmatch(r"International travel: ([A-Z][a-z]+) (20\d\d)", title)
    return (int(found[2]), MONTHS.index(found[1].lower())) if found and found[1].lower() in MONTHS else None


def release(wanted: tuple[int, int] | None) -> Release:
    """The newest edition, or the newest one for the same calendar month as *wanted*."""
    newest: tuple[int, int] | None = None
    for start in (0, 12, 24):
        url = LIST_URL + (f"&start={start}" if start else "")
        listing = load_page(url)
        for entry in listing.data.get("PaginatedBlockPages") or []:
            if not isinstance(entry, dict) or (named_month(clean(entry.get("Title"))) and not entry.get("PageLink")):
                raise SourceError(6, "missing visitor release entry or link", url)
        found: dict[tuple[int, int], Edition] = {m: e for e in listed(listing) if (m := named_month(e.title))}
        if not found:
            raise SourceError(6, "Stats NZ lists no 'International travel: <month>' release; its naming has changed", url)
        newest = newest or max(found)
        if wanted and wanted > newest:
            raise SourceError(2, f"the newest month published is {month_name[newest[1]]} {newest[0]}", url)
        same = [m for m in found if wanted is None or m[1] == wanted[1]]
        if same:
            year, month = max(same)
            page = load_page(found[year, month].url)
            _, link = page.document(r"visitor.arrivals.to.new.zealand")
            item = load_file(link)
            return Release(page, Workbook.read(item.body, link), item.retrieved_at, month, year, (year, month) == newest)
    raise SourceError(6, f"no release for {month_name[wanted[1]]} is in the last three pages of the list", LIST_URL)


def contents(book: Workbook) -> list[Table]:
    out = []
    for name in book.sheets:
        if not name.lower().startswith("contents"):
            continue
        for cells in book.rows(name).values():
            text = next((str(v) for v in cells.values() if re.search(r" of (?:residence of )?visitors", str(v))), "")
            found = re.fullmatch(r"(Key characteristics|[A-Z][a-z]+ of residence) of visitors(?: from (?:the )?(.+?))?, (.+? month|Year ended .+?) 20\d\d\D\d\d", text)
            if found and isinstance(cells.get("A"), int):
                out.append(Table(cells["A"], "characteristics" if found[1].startswith("Key") else "residence", found[2] or "", found[3].startswith("Year")))
    if len(out) < 40:
        raise SourceError(6, f"the workbook's contents list {len(out)} visitor tables where about 62 are expected", book.url)
    return out


def pick(got: Release, kind: str, place: str | None, yearly: bool) -> Table:
    tables = [t for t in contents(got.book) if t.kind == kind and t.yearly == yearly]
    if not place:
        found = [t for t in tables if not t.place]
    else:
        names = choose(SHORT.get(fold(place), place), [t.place for t in tables if t.place], "place", got.book.url)
        if len(names) > 1:
            raise SourceError(2, f"{place!r} fits {', '.join(names)}. Name one", got.book.url)
        found = [t for t in tables if t.place == names[0]]
    if len(found) != 1:
        raise SourceError(6, f"expected one {kind} table for {place or 'all visitors'}, found {len(found)}", got.book.url)
    return found[0]


def read(got: Release, table: Table, skipped: list[str]) -> list[dict[str, Any]]:
    """Every row of one table, with its section heading."""
    sheet = f"Table {table.number}"
    rows = got.book.rows(sheet) if sheet in got.book.sheets else {}
    title = " ".join(clean(rows.get(n, {}).get("A")) for n in (3, 4))
    period = f"Year ended {month_name[got.month]}" if table.yearly else f"{month_name[got.month]} month"
    years = {c: y for c, y in rows.get(7, {}).items() if isinstance(y, int) and 2000 < y < 2100}
    if fold(table.place) not in fold(title) or period.lower() not in title.lower() or "visitors" not in title or max(years.values(), default=0) != got.year:
        raise SourceError(6, f"{sheet} is not the table that the contents promise", got.book.url)
    out, section = [], "Total"
    for line, cells in sorted(rows.items()):
        if line < 8:
            continue
        label = clean(re.sub(r"\(\d+\)$", "", str(cells.get("B") or cells.get("A") or "")))
        if not any(c in cells for c in years):
            if "A" in cells and "B" not in cells:
                section = label
            continue
        unit = "days" if label == "Median" else "arrivals"
        values = []
        for column, year in years.items():
            value = number(cells.get(column))
            if value is None:
                skipped.append(f"{section}, {label}, {year}: {cells.get(column, 'blank')}")
            else:
                values.append({"year": year, "value": round(value, 2)})
        change, percent = number(cells.get("H")), number(cells.get("I"))
        out.append({"section": section, "item": label, "unit": unit, "period": period, "values": values,
                    "published_change": round(change, 2) if change is not None else None, "published_change_percent": percent})
    if not out or not out[0]["item"].startswith("Total"):
        raise SourceError(6, f"{sheet} no longer starts with a total", got.book.url)
    return out


def answer(got: Release, table: Table, rows: list[dict[str, Any]], skipped: list[str], wanted: tuple[int, int] | None, sampled: bool) -> dict[str, Any]:
    if wanted:
        years = sorted({v["year"] for r in rows for v in r["values"]})
        if wanted[0] not in years:
            raise SourceError(2, f"this table covers {month_name[got.month]} of {years[0]} to {years[-1]}" if years else "this row has no figures", got.book.url)
        rows = [{**{k: v for k, v in r.items() if wanted[0] == got.year or not k.startswith("published_change")},
                 "values": [v for v in r["values"] if v["year"] == wanted[0]]} for r in rows]
    return result_envelope(rows, meta_for(
        got.book.url, got.retrieved, f"{month_name[got.month]} {got.year}", page=got.page, skipped=skipped, newest=got.newest, complete=True,
        table=f"Table {table.number}", visitors_from=table.place or "all countries", notes=[NOTE] + ([SAMPLED] if sampled else [])))


def origins(args: argparse.Namespace) -> dict[str, Any]:
    got = release(args.month)
    table = pick(got, "residence", args.within, args.period == "year")
    skipped: list[str] = []
    rows = read(got, table, skipped)
    if args.name:
        wanted = args.name if args.within else {"china": "China, People's Republic of", "south korea": "Korea, Republic of"}.get(
            fold(args.name), SHORT.get(fold(args.name), args.name))
        names = choose(wanted, [r["item"] for r in rows[1:]], "published place (small ones are not listed)", got.book.url)
        rows = [r for r in rows if r["item"] in names]
    return answer(got, table, rows, skipped, args.month, bool(args.within) and table.place != "United Kingdom")


def profile(args: argparse.Namespace) -> dict[str, Any]:
    got = release(args.month)
    table = pick(got, "characteristics", args.place, args.period == "year")
    skipped: list[str] = []
    rows = read(got, table, skipped)
    found = {r["section"] for r in rows[1:]}
    lost = [name for name in DETAILS.values() if not any(s.startswith(name) for s in found)]
    if lost:
        raise SourceError(6, f"Table {table.number} no longer has: {', '.join(lost)}", got.book.url)
    if args.detail:
        rows = [r for r in rows if r["section"].startswith(DETAILS[args.detail])]
    if args.name:
        names = choose(args.name, [r["item"] for r in rows], "published row (small ones are not listed)", got.book.url)
        rows = [r for r in rows if r["item"] in names]
    return answer(got, table, rows, skipped, args.month, fold(table.place) in states(got))


def states(got: Release) -> set[str]:
    """Places that are part of a country, whose figures come from a sample."""
    inside = [t for t in contents(got.book) if t.kind == "residence" and t.place and not t.yearly]
    return {fold(r["item"]) for t in inside for r in read(got, t, [])[1:]}


def total(args: argparse.Namespace) -> dict[str, Any]:
    got = release(None)
    rows = got.book.rows("Tables 1&2") if "Tables 1&2" in got.book.sheets else {}
    out: list[dict[str, Any]] = []
    skipped: list[str] = []
    second = next((n for n, c in rows.items() if c.get("A") == "Table 2"), 0)
    if "Monthly visitor arrivals" not in str(rows.get(3)) or not second:
        raise SourceError(6, "the monthly and annual tables have changed", got.book.url)
    if args.by == "year":
        if not any(n > second and c.get("A") == f"Year ended {month_name[got.month]}" for n, c in rows.items()):
            raise SourceError(6, "annual arrivals table does not match the release month", got.book.url)
        for line, cells in rows.items():
            if line > second and isinstance(cells.get("A"), int):
                value = number(cells.get("B"))
                if value is None:
                    skipped.append(f"{cells['A']}: {cells.get('B', 'blank')}")
                else:
                    out.append({"period": f"Year ended {month_name[got.month]} {cells['A']}", "arrivals": value,
                                "published_change_percent": number(cells.get("D"))})
        last = f"Year ended {month_name[got.month]} {got.year}"
    else:
        heads = {c: m for c, v in rows.get(6, {}).items() if (m := re.fullmatch(r"(20\d\d)(/\d\d)?", str(v)))}
        months = {n: list(month_abbr).index(str(c["A"])[:3]) for n, c in rows.items() if n < second and str(c.get("A", ""))[:3] in list(month_abbr)[1:]
                  and any(h in c for h in heads)}
        january = next((n for n, m in months.items() if m == 1), 0)
        for column, head in heads.items():
            for line, month in months.items():
                value = number(rows[line].get(column))
                year = int(head[1]) + (1 if head[2] and line >= january else 0)
                if value is None:
                    skipped.append(f"{year}-{month:02}: {rows[line].get(column, 'blank')}")
                else:
                    out.append({"period": f"{year}-{month:02}", "arrivals": value})
        last = f"{got.year}-{got.month:02}"
        if len(months) != 12 or len(set(months.values())) != 12 or len(heads) < 3:
            raise SourceError(6, "the monthly table no longer has 12 months in each of its years", got.book.url)
    if not out or (out[-1]["period"] != last and not skipped):
        raise SourceError(6, f"the {args.by} table does not end at {last}", got.book.url)
    return result_envelope(out, meta_for(got.book.url, got.retrieved, f"{month_name[got.month]} {got.year}", page=got.page, skipped=skipped, complete=True,
                                         table="Table 2" if args.by == "year" else "Table 1", unit="arrivals", notes=[NOTE]))


def show(args: argparse.Namespace, payload: dict[str, Any]):
    if args.command == "total":
        for r in payload["results"]:
            change = r.get("published_change_percent")
            yield f"{r['period']}: {r['arrivals']:,}" + (f" ({change:+}%)" if change is not None else "")
        return
    if payload["results"]:
        yield f"Visitors from {payload['meta']['visitors_from']}, {payload['results'][0]['period']}"
    section = None
    for r in payload["results"]:
        if r["section"] != section and r["section"] != "Total":
            yield f"{r['section']}:"
        section = r["section"]
        change = r.get("published_change_percent")
        yield f"  {r['item']}: " + ", ".join(f"{v['year']} {v['value']:,}" for v in r["values"]) + (
            " days" if r["unit"] == "days" else "") + (f" ({change:+}%)" if change is not None else "")


def build() -> argparse.ArgumentParser:
    parser = ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    whole = sub.add_parser("total", help="all visitors by month or by year ended")
    whole.add_argument("--by", choices=["month", "year"], default="month")
    whole.set_defaults(run=total)
    where = sub.add_parser("origins", help="visitors by country, or by state or province of one country")
    where.add_argument("--within", help="Australia, China, Japan, United Kingdom, United States or Canada")
    where.add_argument("--name", help="words from the country, region, state or province")
    where.set_defaults(run=origins)
    who = sub.add_parser("profile", help="purpose, age, stay, airport and citizenship of visitors")
    who.add_argument("--from", dest="place", help="country or state; everywhere when left out")
    who.add_argument("--detail", choices=list(DETAILS))
    who.add_argument("--name", help="words from a row, such as holiday or Queenstown")
    who.set_defaults(run=profile)
    for command in (where, who):
        command.add_argument("--period", choices=["month", "year"], default="month", help="one month, or the 12 months ended with it")
        command.add_argument("--month", type=month_arg, metavar="YYYY-MM", help="default: the newest month and the four years before")
    for command in (whole, where, who):
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(sys.argv[1:] if argv is None else argv, build, LIST_URL, show)


if __name__ == "__main__":
    raise SystemExit(main())
