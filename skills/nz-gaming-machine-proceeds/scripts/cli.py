#!/usr/bin/env python3
"""Gaming machine proceeds, venues and machines by quarter, from the Department of Internal Affairs' dashboard file."""
from __future__ import annotations

import argparse
import csv
import io
import re
from calendar import monthrange
from datetime import date
from typing import Any

from figurenz import (
    ROOT, ArgumentParser, SkillError, Table, dated, fold, limited, load, match_place, newest_edition, number, pick_years, positive_int, run,
    warn,
)

TABLE = Table(
    query="gaming machines venues proceeds",
    title=r"Gambling - Gaming Machines, venues and total gaming machine proceeds by territorial authority Q\d \d{4}-Q\d \d{4}",
    provider="Department of Internal Affairs",
    slug="CEjIc6u8kRue3lQY",
)
SOURCE_URL = ROOT + "table/" + TABLE.slug
PUBLISHER = "Department of Internal Affairs, republished by Figure.NZ"
NEWER = "https://www.dia.govt.nz/gambling-statistics-gmp-dashboard"
BASIS = (
    "Gaming machine proceeds are the money players put in less what the machines paid out, so what players lost, in the three months to "
    "quarter_ended, in dollars of the day. Venues and machines are those licensed on its last day. Pubs, clubs and TABs only, not casinos."
)
HEADINGS = ["Quarter", "Year", "Territorial Authority", "Territorial Authority - Final", "Region", "Category", "Value", "Units"]
CATEGORIES = {"GMP": ("proceeds_nzd", "$"), "Venues": ("venues", "Count"), "EGMs": ("machines", "Count")}
FIELDS = [field for field, _ in CATEGORIES.values()]
MONTHS = {"mar": 3, "jun": 6, "sep": 9, "dec": 12}
MAX_AGE_DAYS = 200  # a quarter came out at Figure.NZ about nine weeks after it ended
BOARD = "Auckland Council - "

Place = dict[str, Any]


def read(body: bytes) -> dict[str, Any]:
    """places: name -> region, combined name, and quarter end -> field -> amount."""
    try:
        rows = list(csv.DictReader(io.StringIO(body.decode("utf-8-sig"))))
    except (UnicodeDecodeError, csv.Error) as exc:
        raise SkillError(6, f"source schema changed: the file is not readable as CSV ({exc})") from exc
    if not rows or list(rows[0]) != HEADINGS:
        raise SkillError(6, f"source schema changed: the file is headed {list(rows[0])[:8] if rows else 'with nothing'}")
    places: dict[str, Place] = {}
    skipped: list[str] = []
    for line, row in enumerate(rows, 2):
        if row["Category"] not in CATEGORIES:
            continue
        field, unit = CATEGORIES[row["Category"]]
        when = re.match(r"1/(0?3|0?6|0?9|12)/(\d{4})(?: |$)", row["Quarter"] or "")
        name = " ".join((row["Territorial Authority"] or "").split())
        if not when or not name or row["Units"] != unit:
            skipped.append(f"line {line} ({name or 'no district'}, {row['Quarter']}, {row['Category']})")
            continue
        end = date(int(when[2]), int(when[1]), monthrange(int(when[2]), int(when[1]))[1]).isoformat()
        place = places.setdefault(name, {"region": row["Region"], "quarters": {}, "combined": {}})
        cells = place["quarters"].setdefault(end, {})
        if field in cells:
            raise SkillError(6, f"source schema changed: {name} has two {row['Category']} rows for {end}")
        cells[field] = row["Value"]
        extra = re.search(r"\((.*includes.*)\)", row["Territorial Authority - Final"] or "")
        if extra:
            place["combined"][end] = extra[1]
    if len({field for place in places.values() for cells in place["quarters"].values() for field in cells}) != len(FIELDS):
        raise SkillError(6, "source schema changed: proceeds, venues or machines are missing")
    return {"places": places, "skipped": skipped}


def display(name: str) -> str:
    return name.removeprefix(BOARD).replace(" - ", "-") if name.startswith(BOARD) else name


def covers(note: str, quarter: str) -> bool:
    """Whether 'June 2019 quarter onwards includes X' or 'March 2021 quarter includes X' is about this quarter."""
    when = re.match(r"(\w{3})\w* (\d{4}) quarter( onwards)? includes", note)
    if not when or when[1].lower() not in MONTHS:
        return True
    start = f"{when[2]}-{MONTHS[when[1].lower()]:02d}"
    return quarter[:7] >= start if when[3] else quarter[:7] == start


def one(places: dict[str, Place], name: str, quarter: str) -> dict[str, Any]:
    cells = places[name]["quarters"].get(quarter)
    if cells is None:
        short = name.removesuffix(" District").removesuffix(" City")
        inside = [display(other) for other, place in places.items() if short in place["combined"].get(quarter, "") and covers(place["combined"][quarter], quarter)]
        note = "the source has no row for this quarter; not a zero" + (f". It is counted with {inside[0]}" if inside else "")
        return {**dict.fromkeys(FIELDS), "note": note}
    values, notes = {}, []
    for field in FIELDS:
        values[field], why = number(cells.get(field))
        if why:
            notes.append(f"{field}: {why}")
    combined = places[name]["combined"].get(quarter)
    if combined and covers(combined, quarter):
        notes.append(f"{combined}, as the source combines them")
    return {**values, "note": "; ".join(notes) or None}


def added_up(places: dict[str, Place], names: list[str], quarter: str, meta: dict[str, Any], what: str) -> dict[str, Any]:
    """The file has no totals, so add up its rows, naming any that cannot be used."""
    totals: dict[str, Any] = {}
    present = [name for name in names if quarter in places[name]["quarters"]]
    for field in FIELDS:
        amounts = {name: number(places[name]["quarters"][quarter].get(field))[0] for name in present}
        bad = [display(name) for name, amount in amounts.items() if amount is None]
        if bad:
            warn(meta, f"PARTIAL: {what} {field} for {quarter} leaves out {', '.join(bad[:5])}{' and more' if len(bad) > 5 else ''}, which had no usable figure.")
        good = [amount for amount in amounts.values() if amount is not None]
        totals[field] = round(sum(good), 2) if good else None
    return {**totals, "note": f"added up from the source's {len(present)} rows for {what}" if present else "the source has no rows for this quarter; not a zero"}


def cmd_area(args: argparse.Namespace, meta: dict[str, Any]) -> list[dict[str, Any]]:
    slug = newest_edition(TABLE, meta)
    meta["source_url"], meta["download_url"] = f"{ROOT}table/{slug}", f"{ROOT}table/{slug}/download-source-dataset"
    data, meta["retrieved_at"] = load(meta["download_url"], read)
    places: dict[str, Place] = data["places"]
    if data["skipped"]:
        warn(meta, f"PARTIAL: {len(data['skipped'])} source rows were unreadable and left out: {'; '.join(data['skipped'][:3])}")
    quarters = sorted({quarter for place in places.values() for quarter in place["quarters"]})
    dated(meta, date.fromisoformat(quarters[-1]), MAX_AGE_DAYS, "quarter")
    meta["newer_national_figures"] = NEWER
    chosen = quarters[-1:]
    if args.quarter or args.year not in (None, "latest"):
        of_kind = [quarter for quarter in quarters if args.quarter in (None, "all") or int(quarter[5:7]) == MONTHS[args.quarter]]
        years = set(pick_years(args.year, {int(quarter[:4]): int(quarter[:4]) for quarter in of_kind}))
        chosen = [quarter for quarter in of_kind if int(quarter[:4]) in years]

    boards = [name for name in places if name.startswith(BOARD)]
    out: list[dict[str, Any]] = []
    if args.region is not None:
        regions = sorted({place["region"] for place in places.values()})
        for region in regions if args.region == "all" else [match_place(args.region, regions, "region", {})]:
            names = [name for name, place in places.items() if place["region"] == region]
            out += [{"area": region, "area_type": "region", "quarter_ended": quarter, **added_up(places, names, quarter, meta, region)} for quarter in chosen]
    elif args.district is None:
        out = [{"area": "New Zealand", "area_type": "national", "quarter_ended": quarter, **added_up(places, list(places), quarter, meta, "New Zealand")} for quarter in chosen]
    elif fold(args.district) in ("auckland", "auckland city", "auckland council"):
        out = [{"area": "Auckland (all local boards)", "area_type": "district", "quarter_ended": quarter, **added_up(places, boards, quarter, meta, "Auckland")} for quarter in chosen]
    else:
        shown = {display(name): name for name in sorted(places)}
        aliases = {"Christchurch": "Christchurch City Including Banks Peninsula Ward", "Christchurch City": "Christchurch City Including Banks Peninsula Ward", "Tauranga City": "Tauranga District"}
        if re.search(r"\b(great barrier|aotea)\b", args.district, re.I) and not any("great barrier" in name.lower() for name in shown):
            raise SkillError(2, "the source has no row for the Great Barrier (Aotea) local board, so there is no figure to give; that does not mean zero")
        for label in shown if args.district == "all" else [match_place(args.district, shown, "district", aliases)]:
            name = shown[label]
            kind = "Auckland local board" if name in boards else "district"
            out += [{"area": label, "area_type": kind, "quarter_ended": quarter, **one(places, name, quarter)} for quarter in chosen]
    rows = limited(out, args.limit, meta)
    gaps = sum(any(row[field] is None for field in FIELDS) for row in rows)
    if gaps:
        warn(meta, f"{gaps} of the rows shown have no published figures; see their note.")
    return rows


def build_parser() -> argparse.ArgumentParser:
    parser = ArgumentParser(description="Money lost on gaming machines, and venues and machines, by quarter", allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    area = commands.add_parser("area", help="proceeds, venues and machines for New Zealand (default), a region, or a district", allow_abbrev=False)
    place = area.add_mutually_exclusive_group()
    place.add_argument("--region", help="region, or all")
    place.add_argument("--district", help="district, city or Auckland local board, or all")
    area.add_argument("--year", help="latest (default, the newest quarter), all, 2025 or 2015-2026")
    area.add_argument("--quarter", choices=(*MONTHS, "all"), help="only quarters ending in this month")
    area.add_argument("--limit", type=positive_int, default=200, help="most rows to return (default 200)")
    area.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    area.set_defaults(func=cmd_area)
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(argv, build_parser, source_url=SOURCE_URL, publisher=PUBLISHER, basis=BASIS)


if __name__ == "__main__":
    raise SystemExit(main())
