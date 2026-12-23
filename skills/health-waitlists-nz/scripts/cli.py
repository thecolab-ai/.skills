#!/usr/bin/env python3
"""Hospital specialist and planned-treatment waitlists by district and specialty."""
from __future__ import annotations

import argparse
from datetime import date
from typing import Any

import waitlists as source
from support import ArgumentParser, SkillError, limit_rows, match_name, positive_int, run

BASE_META = {
    "source_url": source.file_url((2026, 1)),
    "publisher": "Health New Zealand | Te Whatu Ora",
    "licence": "CC BY 4.0 (https://www.healthnz.govt.nz/copyright)",
    "note": (
        "Counts of people in the queue on one day, split at 120 days. They are not waiting times and do not "
        "predict anyone's wait. If your condition gets worse, contact your GP or Healthline 0800 611 116; in an emergency call 111."
    ),
}
SMALL_NOTE = (
    "<5 means Health NZ hid a count of 1 to 4 in the file read, as its Q3 and Q4 2025-26 files do. "
    "Any other small number is the one it published, as in its Q1 2026-27 file."
)
NO_ROW_NOTE = (
    "districts_without_row names districts in the area that have no row for what was asked, so the total leaves them out. "
    "The source does not say why: a district may not run that specialty, or may have nobody waiting. Do not read it as a zero."
)
SPECIALTY_ALIASES = {"ent": "ear nose throat"}


def current_date() -> date:
    return date.today()


def specialty_aliases(kind: str) -> dict[str, str]:
    return SPECIALTY_ALIASES if kind == "fsa" else {}


def open_lists(kinds: list[str], meta: dict[str, Any]) -> tuple[dict[str, list[source.Row]], date]:
    today = current_date()
    book, quarter = source.load(today, meta)
    data = {kind: source.read_list(book, kind) for kind in kinds}
    latest = date.min
    for rows in data.values():
        previous = latest
        latest = source.describe(book, quarter, rows, today, meta) if latest == date.min else max(row.month for row in rows)
        if previous not in (date.min, latest):
            raise SkillError(6, "waitlist file is inconsistent: its two lists end in different months")
    meta["small_counts"] = SMALL_NOTE
    return data, latest


def pick_month(text: str | None, rows: list[source.Row], latest: date) -> date:
    if text is None:
        return latest
    month = source.parse_month(text)
    if not any(row.month == month for row in rows):
        raise SkillError(2, f"no data for {text}; months run from {min(row.month for row in rows):%Y-%m} to {latest:%Y-%m}")
    return month


def narrow(rows: list[source.Row], args: argparse.Namespace) -> tuple[list[source.Row], dict[str, str]]:
    """Apply name filters; unknown names are errors, never empty answers."""
    if args.ethnicity and args.type == "fsa":
        raise SkillError(2, "Health NZ does not publish ethnicity for the FSA list; use --type elective")
    fixed: dict[str, str] = {}
    for name in ("region", "district", "specialty", "ethnicity"):
        wanted = getattr(args, name)
        if wanted is None:
            continue
        aliases = specialty_aliases(args.type) if name == "specialty" else None
        fixed[name] = match_name(wanted, [str(getattr(row, name)) for row in rows], name, aliases)
    if "region" in fixed and "district" in fixed:
        regions = {row.region for row in rows if row.district == fixed["district"]}
        if fixed["region"] not in regions:
            raise SkillError(2, f"{fixed['district']} is listed under {', '.join(sorted(regions))}, not {fixed['region']}")
    return [row for row in rows if all(getattr(row, key) == value for key, value in fixed.items())], fixed


def place(fixed: dict[str, str]) -> dict[str, str]:
    return fixed if "region" in fixed or "district" in fixed else {"area": "New Zealand", **fixed}


def explain_gaps(records: list[dict[str, Any]], meta: dict[str, Any]) -> list[dict[str, Any]]:
    """Say what a total that leaves districts out means."""
    if any("districts_without_row" in record for record in records):
        meta["districts_without_row"] = NO_ROW_NOTE
    return records


def cmd_latest(args: argparse.Namespace, meta: dict[str, Any]) -> list[dict[str, Any]]:
    data, latest = open_lists(["fsa", "elective"], meta)
    return [
        {
            "type": kind,
            "waitlist": source.LISTS[kind]["label"],
            "population": source.LISTS[kind]["population"],
            "first_month": min(row.month for row in rows).isoformat(),
            "latest_month": latest.isoformat(),
            "districts": sorted({row.district for row in rows}),
            "districts_by_region": {
                region: sorted({row.district for row in rows if row.region == region})
                for region in sorted({row.region for row in rows})
            },
            **({"ethnicities": sorted({row.ethnicity for row in rows if row.ethnicity})} if kind == "elective" else {}),
            "specialties": sorted({row.specialty for row in rows}),
        }
        for kind, rows in data.items()
    ]


def cmd_summary(args: argparse.Namespace, meta: dict[str, Any]) -> list[dict[str, Any]]:
    data, latest = open_lists(["fsa", "elective"], meta)
    records = []
    for kind, rows in data.items():
        month = pick_month(args.month, rows, latest)
        source.check_coverage(rows, month, meta)
        regions = source.district_regions(rows)
        records.append(source.total_rows(kind, month, {"area": "New Zealand"}, [row for row in rows if row.month == month], regions))
    return explain_gaps(records, meta)


def cmd_waits(args: argparse.Namespace, meta: dict[str, Any]) -> list[dict[str, Any]]:
    if args.by == "ethnicity" and args.type == "fsa":
        raise SkillError(2, "Health NZ does not publish ethnicity for the FSA list; use --type elective")
    data, latest = open_lists([args.type], meta)
    meta["population"] = source.LISTS[args.type]["population"]
    rows = data[args.type]
    month = pick_month(args.month, rows, latest)
    source.check_coverage(rows, month, meta)
    chosen, fixed = narrow(rows, args)
    chosen = [row for row in chosen if row.month == month]
    regions = source.district_regions(rows)
    if args.by in fixed:
        raise SkillError(2, f"--by {args.by} and --{args.by} cannot be used together")
    if args.by is None or not chosen:
        return explain_gaps([source.total_rows(args.type, month, place(fixed), chosen, regions)], meta)
    # Only places inside the area asked for can be missing from it.
    area = {key: value for key, value in fixed.items() if key in ("region", "district")} if args.by in ("region", "district") else {}
    inside = [row for row in rows if row.month == month and all(getattr(row, key) == value for key, value in area.items())]
    absent = sorted({str(getattr(row, args.by)) for row in inside} - {str(getattr(row, args.by)) for row in chosen})
    if absent:
        meta["no_row_in_source_for"] = absent
    records = source.group(args.type, month, chosen, args.by, fixed, regions)
    doubt = source.ranking_warning(records, args.by, args.limit)
    if doubt:
        meta.setdefault("warnings", []).append(doubt)
    return explain_gaps(limit_rows(records, args.limit, meta), meta)


def cmd_trend(args: argparse.Namespace, meta: dict[str, Any]) -> list[dict[str, Any]]:
    data, latest = open_lists([args.type], meta)
    meta["population"] = source.LISTS[args.type]["population"]
    rows = data[args.type]
    months = sorted({row.month for row in rows})
    end = pick_month(args.end, rows, latest)
    if args.start is not None:
        start = pick_month(args.start, rows, latest)
        if start > end:
            raise SkillError(2, "--from must not be after --to")
        expected = (end.year - start.year) * 12 + end.month - start.month + 1
    else:  # --months counts back from the last month asked for, not from the newest
        expected = args.months
        first = end.year * 12 + end.month - args.months
        start = max(months[0], end.replace(year=max(first // 12, 1), month=first % 12 + 1, day=1))
    chosen, fixed = narrow(rows, args)
    regions = source.district_regions(rows)
    records = []
    for month in months:
        if start <= month <= end:
            source.check_coverage(rows, month, meta)
            records.append(source.total_rows(args.type, month, place(fixed), [row for row in chosen if row.month == month], regions))
    if len(records) != expected:
        meta.setdefault("warnings", []).append(
            f"PARTIAL: {expected - len(records)} of the {expected} month(s) asked for are not in the file, which starts at {months[0]:%Y-%m}."
        )
    if len({tuple(record.get("districts_without_row", [])) for record in records}) > 1:
        meta.setdefault("warnings", []).append(
            "The months do not all cover the same districts (see districts_without_row), so part of a change between them may be that."
        )
    return explain_gaps(records, meta)


def build_parser() -> argparse.ArgumentParser:
    parser = ArgumentParser(description="Health NZ specialist and planned-treatment waitlists")
    commands = parser.add_subparsers(dest="command", required=True)

    def add(name: str, func: Any, text: str) -> argparse.ArgumentParser:
        command = commands.add_parser(name, help=text)
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
        command.set_defaults(func=func)
        return command

    def add_filters(command: argparse.ArgumentParser) -> None:
        command.add_argument("--type", choices=("fsa", "elective"), required=True, help="fsa: waiting to first see a specialist; elective: waiting for planned treatment")
        command.add_argument("--region", help="Health NZ region")
        command.add_argument("--district", help="hospital district, for example Canterbury")
        command.add_argument("--specialty", help="specialty, for example cardiology")
        command.add_argument("--ethnicity", help="elective list only")

    add("latest", cmd_latest, "newest file, its dates, and the location, specialty and ethnicity names it uses")
    summary = add("summary", cmd_summary, "national totals for both lists")
    summary.add_argument("--month", help="month to report, YYYY-MM (default: newest)")
    waits = add("waits", cmd_waits, "one month, filtered and optionally split")
    add_filters(waits)
    waits.add_argument("--by", choices=("region", "district", "specialty", "ethnicity"), help="split the answer, longest queue first")
    waits.add_argument("--month", help="month to report, YYYY-MM (default: newest)")
    waits.add_argument("--limit", type=positive_int, default=50, help="most rows to return (default 50)")
    trend = add("trend", cmd_trend, "month-by-month totals")
    add_filters(trend)
    trend.add_argument("--from", dest="start", help="first month, YYYY-MM")
    trend.add_argument("--to", dest="end", help="last month, YYYY-MM (default: newest)")
    trend.add_argument("--months", type=positive_int, default=13, help="months to show when --from is not given (default 13)")
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(argv, build_parser, BASE_META)


if __name__ == "__main__":
    raise SystemExit(main())
