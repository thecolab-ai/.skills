#!/usr/bin/env python3
"""Early childhood education before starting school, from the Ministry of Education's prior participation workbook."""
from __future__ import annotations

import argparse
import re
from calendar import monthrange
from datetime import date
from typing import Any

from figurenz import (
    ROOT, ArgumentParser, SkillError, Table, dated, fold, grid, limited, match_name, match_place, number, open_workbook, pick_years,
    positive_int, run, sheet_rows, warn,
)
from workbook import Workbook

TABLE = Table(
    query="prior participation in ECE territorial authority",
    title=r"Education - Prior participation in ECE by ethnic group and territorial authority \w{3} \d{4}-\w{3} \d{4}",
    provider="Ministry of Education",
    slug="4LFkoWXxRLJ57djP",
)
SOURCE_URL = ROOT + "table/" + TABLE.slug
PUBLISHER = "Ministry of Education, republished by Figure.NZ"
BASIS = (
    "Children who started school in the 12 months to the period end. Attended means regularly attending early childhood education in the "
    "six months before starting school. The rate is attended out of attended plus did not attend, so it leaves out unknowns."
)
MONTHS = {"Mar": 3, "Jun": 6, "Sep": 9, "Dec": 12}
QUARTER = re.compile(r"(Mar|Jun|Sep|Dec) (\d{4})")
MEASURES = {"Prior participation rate": "rate_percent", "Attended": "attended", "Did not attend": "did_not_attend", "Unknown": "unknown", "Total": "total"}
# kind -> sheet, its heading for the kind, and every heading after Participation Type
SHEETS = {
    "region": ("PPN4", ("Regional Council", "Gender", "Ethnicity")),
    "district": ("PPN5", ("Territorial authority and Auckland local board", "Ethnicity")),
    "equity-band": ("PPN2", ("School EQI Band", "Gender", "Ethnicity")),
    "equity-group": ("PPN3", ("School EQI Group", "Gender", "Ethnicity")),
}
SUPPRESSED = {"n": "withheld by the source because so few children are involved"}
MAX_AGE_DAYS = 240  # the Ministry updates this every quarter

Data = dict[str, dict[tuple[str, str, str], dict[str, dict[str, object]]]]


def read(book: Workbook) -> Data:
    """kind -> (label, gender, ethnicity) -> measure -> period -> cell."""
    out: Data = {}
    for kind, (sheet, heads) in SHEETS.items():
        table = grid(sheet_rows(book, sheet), QUARTER, sheet, labels=len(heads) + 1)
        found = [fold(head) for head in table.headings[: len(heads) + 1]]
        if found[2:] != [fold(head) for head in heads[1:]] or not found[1].startswith(fold(heads[0])[:21]):
            raise SkillError(6, f"source schema changed: sheet {sheet!r} is headed {table.headings[: len(heads) + 1]}")
        rows: dict[tuple[str, str, str], dict[str, dict[str, object]]] = {}
        for labels, values in table.rows:
            field = MEASURES.get(labels[0])
            if field is None:
                raise SkillError(6, f"source schema changed: unknown participation type {labels[0]!r} in sheet {sheet!r}")
            key = (labels[1], labels[2] if len(heads) == 3 else "Total", labels[-1])
            if field in rows.setdefault(key, {}):
                raise SkillError(6, f"source schema changed: {labels} appears twice in sheet {sheet!r}")
            rows[key][field] = {period: values.get(column) for column, period in table.columns.items()}
        if set(rows.get(("Total", "Total", "Total"), {})) != set(MEASURES.values()):
            raise SkillError(6, f"source schema changed: sheet {sheet!r} has no complete national total")
        out[kind] = rows
    return out


def period_end(period: str) -> date:
    month, year = MONTHS[period[:3]], int(period[4:])
    return date(year, month, monthrange(year, month)[1])


def records(args: argparse.Namespace, meta: dict[str, Any], rows: Any, picks: list[tuple[tuple[str, str, str], dict[str, str]]]) -> list[dict[str, Any]]:
    periods = sorted(rows["Total", "Total", "Total"]["rate_percent"], key=period_end)
    dated(meta, period_end(periods[-1]), MAX_AGE_DAYS, "quarter")
    if args.quarter == "all":
        years = sorted({int(period[4:]) for period in periods})
        chosen_years = pick_years(args.year, {year: year for year in years})
        chosen = [period for period in periods if int(period[4:]) in chosen_years]
        if len(chosen) > 1:
            meta["basis"] += " Each period covers 12 months, so periods a quarter apart overlap and must not be added."
    else:
        month = (args.quarter or periods[-1][:3]).title()
        chosen = pick_years(args.year, {int(period[4:]): period for period in periods if period[:3] == month}, f"year to {month}")
    out = []
    for key, described in picks:
        for period in chosen:
            row: dict[str, Any] = {**described, "year_ended": period_end(period).isoformat()}
            notes: dict[str, None] = {}
            for field in MEASURES.values():
                value, note = number(rows[key].get(field, {}).get(period), SUPPRESSED)
                row[field] = value
                if note:
                    notes[f"{field.replace('_', ' ')}: {note}"] = None
            missing = [field for field in ("attended", "did_not_attend", "unknown") if row[field] is None]
            if len(missing) == 1 and row["total"] is not None and sum(row[field] or 0 for field in ("attended", "did_not_attend", "unknown")) == row["total"]:
                name = missing[0].replace("_", " ")
                notes = {note: None for note in notes if not note.startswith(f"{name}: ")}
                notes[f"{name}: no figure in the source, but the other counts already add up to the total, so none"] = None
            whole = len(notes) == len(MEASURES) and len({note.split(": ", 1)[1] for note in notes}) == 1
            row["note"] = next(iter(notes)).split(": ", 1)[1] if whole else "; ".join(notes) or None
            out.append(row)
    shown = limited(out, args.limit, meta)
    hidden = sum(1 for row in shown if row["note"])
    if hidden:
        warn(meta, f"{hidden} of the rows shown lack some or all published figures; see their note.")
    return shown


def ethnicities(args: argparse.Namespace, rows: Any) -> list[str]:
    names = list(dict.fromkeys(key[2] for key in rows))
    if args.ethnicity is None:
        return ["Total"]
    if args.ethnicity == "all":
        return names
    return [match_name(args.ethnicity, names, "ethnicity", aliases={"European": "European/Pākehā", "Pākehā": "European/Pākehā", "Pasifika": "Pacific"})]


def cmd_area(args: argparse.Namespace, meta: dict[str, Any]) -> list[dict[str, Any]]:
    kind = "district" if args.district is not None else "region"
    asked = args.district if args.district is not None else args.region
    rows = open_workbook(TABLE, meta, read)[kind]
    names = [name for name in dict.fromkeys(key[0] for key in rows) if name != "Total"]
    if asked is None or fold(asked) in ("new zealand", "nz", "national", "total"):
        chosen = ["Total"]
    else:
        meta["basis"] += " The area is where the school is."
        aliases = {"Auckland": "Total Auckland", "Auckland City": "Total Auckland"} if kind == "district" else {}
        chosen = names if asked == "all" else [match_place(asked, names, kind, aliases)]
        if kind == "district" and asked == "all":
            meta["basis"] += " 'Auckland (all local boards)' already includes each Auckland local board, so don't add both."
    if args.ethnicity is not None:
        meta["basis"] += " A child is counted in every ethnic group they belong to, so groups add to more than the total."

    def describe(label: str) -> dict[str, str]:
        if label == "Total":
            return {"area": "New Zealand", "area_type": "national"}
        name = "Auckland (all local boards)" if label == "Total Auckland" else re.sub(r"^Auckland-\s*", "", label)
        return {"area": name, "area_type": "Auckland local board" if label.startswith("Auckland-") else kind}

    picks = [((label, "Total", ethnicity), {**describe(label), "ethnicity": ethnicity}) for label in chosen for ethnicity in ethnicities(args, rows)]
    return records(args, meta, rows, [pick for pick in picks if pick[0] in rows])


def cmd_breakdown(args: argparse.Namespace, meta: dict[str, Any]) -> list[dict[str, Any]]:
    rows = open_workbook(TABLE, meta, read)["equity-band" if args.by == "gender" else args.by]
    at = 1 if args.by == "gender" else 0
    if at == 0:
        meta["basis"] += " Fewer to More, and Fewest to Most, refer to socio-economic barriers faced by the school's students."
    if args.ethnicity is not None:
        meta["basis"] += " A child is counted in every ethnic group they belong to, so groups add to more than the total."
    names = list(dict.fromkeys(key[at] for key in rows))
    chosen = names if args.group is None else [match_name(args.group, names, args.by)]
    picks = []
    for name in chosen:
        for ethnicity in ethnicities(args, rows):
            key = ("Total", name, ethnicity) if at else (name, "Total", ethnicity)
            if key in rows:
                picks.append((key, {"area": "New Zealand", args.by.replace("-", "_"): name, "ethnicity": ethnicity}))
    return records(args, meta, rows, picks)


def build_parser() -> argparse.ArgumentParser:
    parser = ArgumentParser(description="Early childhood education before starting school in New Zealand", allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)

    def add(name: str, func: Any, help_text: str) -> argparse.ArgumentParser:
        command = commands.add_parser(name, help=help_text, allow_abbrev=False)
        command.add_argument("--ethnicity", help="European/Pākehā, Māori, Pacific, Asian, Other, or all")
        command.add_argument("--year", help="latest (default), all, 2024 or 2019-2026")
        command.add_argument("--quarter", choices=("mar", "jun", "sep", "dec", "all"), help="month the 12-month period ends (default: the newest one's)")
        command.add_argument("--limit", type=positive_int, default=200, help="most rows to return (default 200)")
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
        command.set_defaults(func=func)
        return command

    place = add("area", cmd_area, "New Zealand (default), a region, or a district").add_mutually_exclusive_group()
    place.add_argument("--region", help="region, or all")
    place.add_argument("--district", help="district, city or Auckland local board, or all")
    breakdown = add("breakdown", cmd_breakdown, "national figures by gender or the school's equity index")
    breakdown.add_argument("--by", choices=("gender", "equity-group", "equity-band"), required=True)
    breakdown.add_argument("--group", help="one group, for example --by equity-group --group More")
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(argv, build_parser, source_url=SOURCE_URL, publisher=PUBLISHER, basis=BASIS)


if __name__ == "__main__":
    raise SystemExit(main())
