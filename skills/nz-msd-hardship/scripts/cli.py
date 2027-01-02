#!/usr/bin/env python3
"""Work and Income hardship assistance: quarterly grants and dollars, nationally and by region."""
from __future__ import annotations

from typing import Any

import msd_files as files
import msd_workbook as mw
import skill_base as base
from skill_base import Answer, ArgumentParser, SkillError

SKILL = "nz-msd-hardship"
NATIONAL = "New Zealand"
GRANTS, AMOUNTS = r"^hardship assistance granted in the quarter", r"^hardship assistance amount granted in the quarter"
SUPPLEMENTARY, CIVIL = r"^selected supplementary assistance", r"^civil defence payments granted in the quarter"
CORNERS = {"reason": "assistance reason", "type": "assistance"}
NOTICE = "Grants made in the quarter, not people: one person can have several. All ages. MSD rounds counts to base 3 and dollars to $1."
KAPITI = ("Kāpiti moved from the Central to the Wellington Work and Income region from the March 2024 quarter. "
          "Earlier quarters were not changed, so the two are not comparable across that date")
UNITS = "Other regions"
OTHER = "In regional figures MSD includes emergency housing grants under 'Other'. Only the national table shows them separately"


def open_national() -> tuple[files.Release, dict[str, str]]:
    release = files.newest(files.QUARTERLY, "national-benefit-tables")
    sheets = [name for name in release.book.paths if mw.fold(name).startswith("supplementary")]
    if len(sheets) != 1:
        raise SkillError(6, "The national workbook no longer has one 'Supplementary' sheet")
    return release, {NATIONAL: sheets[0]}


def open_regions() -> tuple[files.Release, dict[str, str]]:
    """The regional workbook, with each sheet under the region's full name from its own heading ('BOP' is Bay of Plenty)."""
    release = files.newest(files.QUARTERLY, "w-i-supplementary-tables")
    sheets: dict[str, str] = {}
    for name in release.book.paths:
        if mw.fold(name).startswith("contents"):
            continue
        heading = next((mw.text(c) for row in release.book.rows(name)[:4] for c in row if mw.text(c)), "")
        sheets[heading.title().replace(" Of ", " of ").replace("Regions", "regions")] = name
    if len(sheets) < 2:
        raise SkillError(6, "The regional workbook no longer has a sheet for each region")
    return release, sheets


def open_area(region: str | None) -> tuple[files.Release, str, str]:
    if region is None or base.plain(region) in ("new zealand", "nz", "national"):
        release, sheets = open_national()
        return release, NATIONAL, sheets[NATIONAL]
    release, sheets = open_regions()
    name = base.pick({"bop": "Bay of Plenty"}.get(base.plain(region), region), list(sheets), "Work and Income region")
    return release, name, sheets[name]


def answer(release: files.Release, rows: list[dict[str, Any]], notes: list[str], warnings: list[str], **extra: Any) -> Answer:
    return Answer(rows, source_url=release.url, latest_data=files.words(release.period), skipped=len(notes),
                  warnings=files.stale(release.period, 6) + warnings + notes, index_url=files.QUARTERLY, **extra)


def region_warnings(names: list[str], periods: list[str]) -> list[str]:
    moved = mw.period_key("Mar_24")
    crosses = mw.period_key(periods[0]) < moved
    return [KAPITI] if crosses and {"Central", "Wellington"} & set(names) else []


def hardship_rows(release: files.Release, area: str, sheet: str, by: str, item: str | None, periods: list[str] | None,
                  notes: list[str], args: Any) -> tuple[list[dict[str, Any]], list[str]]:
    tables = release.tables(sheet)
    grants, amounts = (files.table(tables, title, CORNERS[by]) for title in (GRANTS, AMOUNTS))
    labels = [r.label for r in grants.rows]
    if [mw.fold(r.label) for r in amounts.rows] != [mw.fold(x) for x in labels] or grants.columns != amounts.columns:
        raise SkillError(6, f"The grant and dollar tables for {area} no longer list the same rows and quarters")
    chosen = [base.pick({"power": "Electricity and Gas"}.get(base.plain(item), item), labels, by)] if item else labels
    if release.period not in grants.columns or (periods and not set(periods).issubset(grants.columns)):
        raise SkillError(6, f"Missing hardship quarters for {area}")
    periods = periods or files.choose(args.quarter, args.trend, grants.columns, "quarter")
    out = []
    for period in periods:
        for label in chosen:
            where = f"{area}, {label}, {files.words(period)}"
            out.append({"region": area, "quarter": files.words(period), "quarter_end": files.end(period), by: label,
                        **files.number(grants.find(label).cells[period], "grants", where, notes),
                        **files.number(amounts.find(label).cells[period], "amount_nzd", where, notes)})
    return out, periods


def elsewhere(release: files.Release, area: str, rows: list[dict[str, Any]], args: Any) -> list[str]:
    """What national units granted for the same item. It is large, and is not part of any region's figure."""
    names = [n for n in release.book.paths if mw.fold(n) == mw.fold(UNITS)]
    if area in (NATIONAL, UNITS) or not rows:
        return []
    fallback = [f"Grants from national units are excluded from {area}. Their count could not be confirmed"]
    if not names:
        return fallback
    last = rows[-1]
    item = args.item and last[args.by] or "Total"
    try:
        found, _ = hardship_rows(release, UNITS, names[0], args.by, item, [mw.parse_period(last["quarter"])], [], args)
        count = found[0]["grants"]
    except (SkillError, KeyError):
        return fallback
    return [f"{UNITS!r} is national units such as contact centres. They made {count:,} grants ({item}) across New Zealand in the "
            f"{last['quarter']} quarter, and MSD does not count those in the {area} figure"] if count is not None else fallback


def grants(args: Any) -> Answer:
    release, area, sheet = open_area(args.region)
    notes: list[str] = []
    rows, periods = hardship_rows(release, area, sheet, args.by, args.item, None, notes, args)
    warnings = region_warnings([area], periods) + elsewhere(release, area, rows, args)
    if area != NATIONAL and any(r.get("reason") == "Other" for r in rows):
        warnings.append(OTHER)
    return answer(release, rows, notes, warnings, notice=NOTICE, unit="grants and NZD")


def regions(args: Any) -> Answer:
    """One line for each region, for one reason or type (the published total by default)."""
    release, sheets = open_regions()
    notes: list[str] = []
    rows, periods, failed = [], None, None
    for area, sheet in sheets.items():
        try:
            found, periods = hardship_rows(release, area, sheet, args.by, args.item or "Total", periods, notes, args)
            rows += found
        except SkillError as exc:
            if exc.code == 2:
                raise
            failed = exc
            notes.append(f"{area} left out: {exc}")
    if not rows:
        raise failed or SkillError(6, "No region could be read")
    warnings = region_warnings(list(sheets), periods)
    if rows and rows[0].get("reason") == "Other":
        warnings.append(OTHER)
    return answer(release, rows, notes, warnings, notice=NOTICE, unit="grants and NZD",
                  other_regions="'Other regions' is national units such as contact centres. Their grants are not in the region of the person helped")


def relief_elsewhere(release: files.Release, area: str, periods: list[str]) -> list[str]:
    """Civil Defence payments made by national units. After Cyclone Gabrielle these were most of the total."""
    names = [n for n in release.book.paths if mw.fold(n) == mw.fold(UNITS)]
    if area in (NATIONAL, UNITS) or not names:
        return []
    try:
        row = files.table(release.tables(names[0]), CIVIL).find("Payments granted")
    except SkillError:
        row = None
    if row is None:
        return [f"{UNITS!r}, the national units whose payments are not in the {area} figure, could not be read"]
    counts = {period: files.number(row.cells.get(period, ""), "payments", area, [])["payments"] for period in periods}
    most = max(periods, key=lambda period: counts[period] or 0)
    return [f"{UNITS!r} is national units such as contact centres. They made {counts[most]:,} payments across New Zealand in the "
            f"{files.words(most)} quarter{' (their highest in this answer)' if len(periods) > 1 else ''}, and MSD does not count those "
            f"in the {area} figure"] if counts[most] else []


def simple(args: Any, title: str, convert: Any, **extra: Any) -> Answer:
    release, area, sheet = open_area(args.region)
    found = files.table(release.tables(sheet), title)
    periods = files.choose(args.quarter, args.trend, found.columns, "quarter")
    notes: list[str] = []
    rows = [row for period in periods for row in convert(found, area, period, notes)]
    warnings = region_warnings([area], periods) + (relief_elsewhere(release, area, periods) if title == CIVIL else [])
    return answer(release, rows, notes, warnings, **extra)


def supplementary(args: Any) -> Answer:
    def convert(found: mw.Table, area: str, period: str, notes: list[str]) -> list[dict[str, Any]]:
        return [{"region": area, "quarter": files.words(period), "quarter_end": files.end(period), "assistance": row.label,
                 **files.number(row.cells[period], "people", f"{area}, {row.label}, {files.words(period)}", notes)} for row in found.rows]
    return simple(args, SUPPLEMENTARY, convert, unit="people at quarter end",
                  notice="All ages. One person can get several kinds. For Unsupported Child's and Orphan's Benefit it counts caregivers.")


def civil_defence(args: Any) -> Answer:
    def convert(found: mw.Table, area: str, period: str, notes: list[str]) -> list[dict[str, Any]]:
        count, value = found.find("Payments granted"), found.find("Value of payments granted")
        if not count or not value:
            raise SkillError(6, "The Civil Defence payments table has changed")
        where = f"{area}, Civil Defence, {files.words(period)}"
        return [{"region": area, "quarter": files.words(period), "quarter_end": files.end(period),
                 **files.number(count.cells[period], "payments", where, notes), **files.number(value.cells[period], "amount_nzd", where, notes)}]
    return simple(args, CIVIL, convert, unit="payments and NZD", notice="Payments granted in the quarter. A published 0 is a real zero.")


def options(_args: Any) -> Answer:
    release, sheets = open_regions()
    tables = release.tables(next(iter(sheets.values())))
    by_reason, by_type = (files.table(tables, GRANTS, CORNERS[by]) for by in ("reason", "type"))
    rows = [{"regions": list(sheets), "reasons": [r.label for r in by_reason.rows], "types": [r.label for r in by_type.rows],
             "first_quarter": files.words(by_reason.columns[0]), "last_quarter": files.words(by_reason.columns[-1])}]
    return answer(release, rows, [], [], national_only_reason="Emergency Housing Grant")


def build() -> ArgumentParser:
    parser = ArgumentParser(prog="cli.py", description="Work and Income hardship assistance statistics")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, run, text in (("grants", grants, "hardship grants and dollars, nationally or in one region"),
                            ("regions", regions, "the same figure for every region"),
                            ("supplementary", supplementary, "people getting ongoing supplementary assistance"),
                            ("civil-defence", civil_defence, "Civil Defence payments"),
                            ("options", options, "regions, reasons, types and quarters available")):
        command = commands.add_parser(name, help=text, description=text)
        command.set_defaults(run=run)
        command.add_argument("--json", action="store_true", help="machine-readable output")
        if name == "options":
            continue
        command.add_argument("--quarter", help="quarter such as Sep-26 or 2026-09. Default: the newest")
        command.add_argument("--trend", action="store_true", help="every published quarter (five years)")
        if name != "regions":
            command.add_argument("--region", help="Work and Income region. Default: all of New Zealand")
        if name in ("grants", "regions"):
            command.add_argument("--by", choices=["reason", "type"], default="reason", help="break down by reason (default) or payment type")
            command.add_argument("--item", help="one reason or type, such as food, electricity, medical or SNG")
    return parser


def main(argv: list[str] | None = None) -> int:
    return base.run(argv, build, skill=SKILL, source_url=files.QUARTERLY, publisher=files.PUBLISHER, licence=files.LICENCE)


if __name__ == "__main__":
    raise SystemExit(main())
