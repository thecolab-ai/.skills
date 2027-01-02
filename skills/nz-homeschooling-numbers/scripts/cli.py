#!/usr/bin/env python3
"""New Zealand homeschooling counts by place, age, gender, ethnicity and duration, from the Ministry's workbook."""
from __future__ import annotations

import argparse
import re
import sys
from typing import Any

import figurenz
import tablekit as kit
from figurenz import Table
from tablekit import InputError, SourceChanged

PUBLISHER = "Ministry of Education, republished by Figure.NZ"
PATH = "/download-source-dataset"
TOTAL = "New Zealand"
UNIT = "homeschooled students"
# Breakdown: sheet name, words that must be in its title. The district sheet's own first column is headed
# "Regional Council" by mistake, so the title is what identifies it.
SHEETS = {
    "region": ("Regional Council", "Regional Council"),
    "district": ("Territorial Authority", "Territorial Authority"),
    "age": ("Student Age", "Student Age"),
    "gender": ("Student Gender", "Student Gender"),
    "ethnicity": ("Ethnicity", "Ethnic Group"),
    "duration": ("Duration", "Number of Years in Homeschooling"),
}
TABLE = Table(
    search="homeschooling",
    title=r"Homeschooling - Students by region \d{4}\D\d{4}",
    slug="0zV4Vmt8SrMesuhB",
    provider="Ministry of Education",
    year="",
    dims=[],
    period=lambda year: f"as at 1 July {year}",
    ends=(7, 1, 0),
    due=19,
    notes=["Counts from the Ministry's homeschooling database on 1 July. Te Kura (Correspondence School) students are not included.",
           "'Unknown' is students with no district or region recorded. They are in the New Zealand total only."],
)
AUCKLAND = ("The district table still splits Auckland into the seven councils that merged in 2010. "
            "'Auckland - Auckland CBD' is the old Auckland City. For all of Auckland, use the Auckland Region figure.")


def read(body: bytes) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[int]]:
    """Every figure in the workbook, the cells that could not be read, and the years covered."""
    book = kit.Workbook(body)
    rows: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    covered: list[int] | None = None
    for by, (sheet, words) in SHEETS.items():
        cells = book.sheet(sheet)
        title = cells.get((1, 1), "")
        if not (title.startswith("Number of Homeschoolers by") and words in title and "as at 1 July" in title):
            raise SourceChanged(f"sheet {sheet!r} has a new title: {title[:100]!r}")
        years = {col: int(text) for (row, col), text in cells.items() if row == 3 and re.fullmatch(r"(?:19|20)\d\d", text)}
        ordered = sorted(years.values())
        if not ordered or ordered != list(range(ordered[0], ordered[-1] + 1)) or (covered and covered != ordered):
            raise SourceChanged(f"sheet {sheet!r} no longer has one column for each year")
        covered = ordered
        grouped = by == "ethnicity"  # its groups have a column of their own, printed once each
        lines = sorted({row for row, col in cells if row > 3})
        group, totals = None, 0
        for line in lines:
            label = (cells.get((line, 2)) if grouped else None) or cells.get((line, 1), "")
            if grouped:
                group = cells.get((line, 1)) or group
            if not label or label.startswith("Source"):
                break
            is_total = label == "Total"
            totals += is_total
            for col, year in years.items():
                text = cells.get((line, col))
                value = kit.number(text)
                row = {"year": year, "period": TABLE.period(str(year)), "by": by, "label": TOTAL if is_total else label}
                if grouped and not is_total:
                    row["group"] = group
                if text is not None and (not isinstance(value, int) or value < 0):
                    skipped.append({**row, "said": f"{sheet}, {label}, {year}: {text!r}"[:200]})
                    continue
                row.update(value=value, unit=UNIT)
                if value is None:
                    row["not_published"] = "blank in the source"
                rows.append(row)
        if totals != 1:
            raise SourceChanged(f"sheet {sheet!r} no longer ends with one Total row")
    assert covered is not None
    return rows, skipped, covered


def short(label: str) -> str:
    """'Far North District' without the kind of council, so that both ways of writing it are found."""
    return re.sub(r"\s+(?:District|City|Region|Territory)$", "", label)


def pick_place(asked: str, by: str | None, rows: list[dict[str, Any]]) -> tuple[list[tuple[str, str]], list[str]]:
    """The published places called `asked`, as (breakdown, label). A name can be both a region and a district."""
    if kit.plain(asked) in ("new zealand", "nz", "aotearoa", "national", "total"):
        return [(by or "region", TOTAL)], []
    found, notes = [], []
    levels = [by] if by else ["region", "district"]
    names = {level: {row["label"]: {short(row["label"])} for row in rows if row["by"] == level and row["label"] != TOTAL}
             for level in levels}
    want = kit.plain(asked)
    for level in levels:
        found += [(level, label) for label, others in names[level].items() if want in {kit.plain(label), *map(kit.plain, others)}]
        if level == "district" and not any(kind == level for kind, _ in found):
            # "Manukau" is printed as "Auckland - Manukau District".
            found += [(level, label) for label in names[level]
                      if label.startswith("Auckland - ") and want in {kit.plain(label[11:]), kit.plain(short(label[11:]))}]
    if want in ("auckland", "auckland region", "auckland city", "auckland council") and (by or "district") == "district":
        notes.append(AUCKLAND)
    if not found:
        near = [label for level in levels for label in names[level] if f" {want} " in f" {kit.plain(label)} "]
        hint = f"Labels that contain it: {kit.listing(near)}" if near else f"Published places: {kit.listing(sum(map(list, names.values()), []), 100)}"
        raise InputError(f"--area {asked!r} is not a published place. {hint}")
    return found, notes


def build() -> argparse.ArgumentParser:
    parser = kit.Parser(description="New Zealand homeschooling counts at 1 July each year.", allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True, parser_class=kit.Parser)
    sub = commands.add_parser("figures", help="counts for a place or a breakdown", allow_abbrev=False,
                              description="Counts for a year or a range of years. With no options: the latest New Zealand total.")
    figurenz.add_years(sub)
    sub.add_argument("--area", help="a district, city or region, or New Zealand")
    sub.add_argument("--by", choices=list(SHEETS), help="list every row of one breakdown, or say which kind of --area you mean")
    sub.add_argument("--label", help="one row of an age, gender, ethnicity or duration breakdown")
    kit.add_paging(sub, 100)
    sub.add_argument("--json", action="store_true", help="machine-readable output")
    listed = commands.add_parser("options", help="years, places and labels that can be asked for", allow_abbrev=False)
    listed.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def answer(args: argparse.Namespace) -> tuple[list[dict], dict]:
    edition = figurenz.current_edition(TABLE)
    copy = kit.fetch(edition.page + PATH, figurenz.HOST, read, gap=figurenz.GAP, slow_down=figurenz.SLOW_DOWN, max_bytes=5_000_000)
    rows, skipped, years = read(copy.body)
    meta = figurenz.describe(TABLE, edition, copy, years, PUBLISHER, PATH)
    meta["title"] = f"Homeschooled students in New Zealand as at 1 July, {years[0]}–{years[-1]}"
    if args.command == "options":
        meta["provider_notes"] = edition.provider_notes
        listed: dict[str, dict[str, None]] = {by: {} for by in SHEETS}
        for row in rows:
            listed[row["by"]][row["label"]] = None
        figurenz.report_skipped(meta, skipped, len(skipped))
        return [{"option": "--year", "values": [str(year) for year in years]},
                *({"option": f"--by {by}", "values": list(labels)} for by, labels in listed.items())], meta

    low, high = figurenz.pick_years(args, years)
    if args.area and args.by not in (None, "region", "district"):
        raise InputError(f"the Ministry publishes {args.by} for New Zealand only, so --area cannot be used with --by {args.by}")
    if args.label and (args.area or args.by not in ("age", "gender", "ethnicity", "duration")):
        raise InputError("--label needs --by age, gender, ethnicity or duration. For a place, use --area")
    if args.area:
        wanted, notes = pick_place(args.area, args.by, rows)
        meta["warnings"] += notes
    elif args.by:
        labels = {row["label"]: {row["group"]} if row.get("group") else set() for row in rows if row["by"] == args.by}
        if args.label and args.by == "age" and args.label.strip().isdigit():
            args.label = f"Age {int(args.label):02d}"
        groups = {kit.plain(row["group"]) for row in rows if row.get("group")}
        if args.label and args.by == "ethnicity" and kit.plain(args.label) in groups:
            labels = {name: under for name, under in labels.items() if kit.plain(args.label) in map(kit.plain, under)}
        elif args.label:
            labels = {kit.choose(args.label, {name: set() for name in labels}, "--label", {"total": TOTAL}, loose=True): set()}
        wanted = [(args.by, name) for name in labels]
    else:
        wanted = [("region", TOTAL)]
    keep = set(wanted)
    rows = [row for row in rows if low <= row["year"] <= high and (row["by"], row["label"]) in keep]
    rows.sort(key=lambda row: row["year"])
    meta.update(query={"years": [low, high], "rows": [f"{by}: {label}" for by, label in wanted[:20]]},
                provider_notes=figurenz.short_notes(edition))
    figurenz.report_skipped(meta, [cell for cell in skipped if low <= cell["year"] <= high and (cell["by"], cell["label"]) in keep], len(skipped))
    return kit.page(rows, args, meta), meta


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    return kit.run(argv, build, answer,
                   lambda: kit.base_meta(f"{figurenz.SITE}/table/{TABLE.slug}", PUBLISHER, figurenz.LICENCE.format(owner=TABLE.provider)),
                   ["option", "values"] if "options" in argv[:1] else ["period", "by", "group", "label", "value", "not_published"])


if __name__ == "__main__":
    raise SystemExit(main())
