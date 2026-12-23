#!/usr/bin/env python3
"""Find, validate and total the Health NZ waitlist detail extract."""
from __future__ import annotations

import re
from collections import defaultdict
from calendar import monthrange
from datetime import date
from typing import Any, NamedTuple

from support import SkillError, fetch, stale_warning
from workbook import Workbook, WorkbookError, excel_date

HOST = "static.info.content.health.nz"
FILE_ROOT = "https://static.info.content.health.nz/docs/publications/"
MAX_FILE_BYTES = 30 * 1024 * 1024
MAX_FILE_PROBES = 4
MAX_AGE_DAYS = 230  # a quarter ends, then the file follows about ten weeks later
SMALL = "<5"
CONTENTS = "Contents - Please Read"

LISTS: dict[str, dict[str, Any]] = {
    "fsa": {
        "sheet": "FSA Waitlist",
        "label": "First specialist assessment (FSA) waitlist",
        "population": "people waiting for a first specialist assessment, public hospital services",
        "dimensions": ["Region", "District", "Specialty"],
    },
    "elective": {
        "sheet": "Elective Waitlist",
        "label": "Elective (planned) treatment waitlist",
        "population": "people waiting for elective (planned) treatment, public hospital services",
        "dimensions": ["Region", "District", "Specialty", "Ethnicity"],
    },
}


class Row(NamedTuple):
    month: date
    region: str
    district: str
    specialty: str
    ethnicity: str | None
    under: int | None  # None means the source shows <5
    total: int | None
    fault: bool = False  # the source's under-120 count is negative


def quarter_of(day: date) -> tuple[int, int]:
    """Last completed quarter as (financial year start, quarter); Q1 is July to September."""
    index = day.year * 4 + (day.month - 1) // 3 - 1  # calendar quarter before this one
    year, calendar_quarter = divmod(index, 4)
    return (year, calendar_quarter - 1) if calendar_quarter >= 2 else (year - 1, calendar_quarter + 3)


def previous_quarter(quarter: tuple[int, int]) -> tuple[int, int]:
    year, number = quarter
    return (year, number - 1) if number > 1 else (year - 1, 4)


def quarter_end(quarter: tuple[int, int]) -> date:
    year, number = quarter
    return {1: date(year, 9, 30), 2: date(year, 12, 31), 3: date(year + 1, 3, 31), 4: date(year + 1, 6, 30)}[number]


def file_url(quarter: tuple[int, int]) -> str:
    year, number = quarter
    return f"{FILE_ROOT}waitlist-detail-extract-q{number}-{year}-{(year + 1) % 100:02d}.xlsx"


def load(today: date, meta: dict[str, Any]) -> tuple[Workbook, tuple[int, int]]:
    """Step back through quarter names to the newest file.

    The host answers 403 for a name that does not exist, so only a block-type
    answer moves to the older name. A timeout or server error stops the search:
    falling back then would pass off an old file as the newest.
    """
    quarter = quarter_of(today)
    missing: list[str] = []
    for _ in range(MAX_FILE_PROBES):
        url = file_url(quarter)
        try:
            blob = fetch(url, HOST, max_bytes=MAX_FILE_BYTES)
        except SkillError as exc:
            if exc.code != 4 or exc.retry_after is not None or "rate limited" in str(exc):
                raise
            missing.append(url.rsplit("/", 1)[-1])
            quarter = previous_quarter(quarter)
            continue
        meta["source_url"] = url
        if missing:
            meta.setdefault("warnings", []).append(
                f"No file at the expected newer name(s): {', '.join(missing)}. They may not be published yet, or may have been renamed."
            )
        return open_file(blob), quarter
    raise SkillError(
        4,
        "network error: blocked, or the file names changed: the Health NZ file host refused every expected name "
        f"({', '.join(missing)}).",
    )


def open_file(blob: bytes) -> Workbook:
    try:
        book = Workbook(blob)
    except WorkbookError as exc:
        raise SkillError(6, str(exc)) from exc
    wanted = [CONTENTS, *(spec["sheet"] for spec in LISTS.values())]
    absent = [name for name in wanted if name not in book.sheets]
    if absent:
        raise SkillError(6, f"waitlist file changed: missing worksheet(s) {', '.join(absent)}")
    return book


def _count(value: object, where: str) -> int | None:
    if value == SMALL:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise SkillError(6, f"waitlist file changed: unexpected count {value!r} at {where}")
    return value


def read_list(book: Workbook, kind: str) -> list[Row]:
    spec = LISTS[kind]
    header = ["Measure", "Month End Date", *spec["dimensions"], "Waiting under 120 days", "Total Waiting"]
    rows: list[Row] = []
    seen: set[tuple[object, ...]] = set()
    try:
        source = book.rows(spec["sheet"])
        _, first = next(source, (0, {}))
        found = [first.get(column) for column in range(1, max(first, default=0) + 1)]
        if found != header:
            raise SkillError(6, f"waitlist file changed: {spec['sheet']} columns are {found}, expected {header}")
        for number, cells in source:
            where = f"{spec['sheet']} row {number}"
            if set(cells) != set(range(1, len(header) + 1)):
                raise SkillError(6, f"waitlist file has a missing or extra cell at {where}")
            month = excel_date(cells[2])
            if cells[1] != spec["sheet"] or month is None or month.day != monthrange(month.year, month.month)[1]:
                raise SkillError(6, f"waitlist file changed: unexpected measure or month at {where}")
            labels = [str(cells[column]) for column in range(3, 3 + len(spec["dimensions"]))]
            raw_under = cells[len(header) - 1]
            fault = isinstance(raw_under, int) and raw_under < 0  # 14 historical FSA rows are like this
            under = None if fault else _count(raw_under, where)
            total = _count(cells[len(header)], where)
            if under is not None and total is not None and under > total:
                raise SkillError(6, f"waitlist file is inconsistent: under 120 days exceeds the total at {where}")
            if (total is None and (under or 0) > 4) or (total == 0 and under is None and not fault):
                raise SkillError(6, f"waitlist file is inconsistent: the <5 markers contradict the other count at {where}")
            key = (month, *labels)
            if key in seen:
                raise SkillError(6, f"waitlist file repeats a row at {where}")
            seen.add(key)
            rows.append(Row(month, labels[0], labels[1], labels[2], labels[3] if len(labels) > 3 else None, under, total, fault))
    except WorkbookError as exc:
        raise SkillError(6, str(exc)) from exc
    if not rows:
        raise SkillError(6, f"waitlist file has no rows in {spec['sheet']}")
    return rows


def describe(book: Workbook, quarter: tuple[int, int], rows: list[Row], today: date, meta: dict[str, Any]) -> date:
    """Check the data really is for the quarter in the file name, and record its dates."""
    latest = max(row.month for row in rows)
    if latest != quarter_end(quarter):
        raise SkillError(
            6, f"waitlist file is not what its name says: newest month is {latest}, expected {quarter_end(quarter)}"
        )
    meta["latest_data"] = latest.isoformat()
    try:
        notes = [str(value) for _, cells in book.rows(CONTENTS) for value in cells.values()]
    except WorkbookError as exc:
        raise SkillError(6, str(exc)) from exc
    stated = next((note for note in notes if note.startswith("Date range in this extract")), None)
    if stated:
        meta["source_statement"] = stated
    warning = stale_warning(latest, MAX_AGE_DAYS, today, "newest month in the newest file found")
    if warning:
        meta.setdefault("warnings", []).append(warning)
    return latest


def check_coverage(rows: list[Row], month: date, meta: dict[str, Any]) -> None:
    """A month missing a whole district is partial, not a smaller queue."""
    absent = sorted({row.district for row in rows} - {row.district for row in rows if row.month == month})
    if absent:
        meta.setdefault("warnings", []).append(f"PARTIAL: {month} has no rows for {', '.join(absent)}; totals leave them out.")


def total_rows(kind: str, month: date, labels: dict[str, str], rows: list[Row], regions: dict[str, str]) -> dict[str, Any]:
    """Add up source rows. Published counts are shown as they are, however small.

    Hidden cells make a total unknown, with its possible range. `regions` gives every
    district's region: a total names the districts in its area that have no row in it.
    """
    record: dict[str, Any] = {
        "waitlist": LISTS[kind]["label"],
        "as_at": month.isoformat(),
        **labels,
        "unit": "people waiting (count)",
        "threshold": "120 days",
    }
    absent = [] if "district" in labels else sorted(
        {name for name, region in regions.items() if labels.get("region", region) == region} - {row.district for row in rows}
    )
    if not rows:
        return {
            **record,
            **({"districts_without_row": absent} if absent else {}),
            "total_waiting": None,
            "waiting_under_120_days": None,
            "waiting_120_days_or_more": None,
            "percent_under_120_days": None,
            "status": "no row in the source for this combination; not a zero",
        }
    hidden_total = sum(row.total is None for row in rows)
    hidden_under = sum(row.under is None and not row.fault for row in rows)
    faults = [row for row in rows if row.fault]
    total = None if hidden_total else sum(row.total or 0 for row in rows)
    under = None if hidden_under or faults else sum(row.under or 0 for row in rows)
    over = total - under if total is not None and under is not None else None
    record["total_waiting"] = total
    record["waiting_under_120_days"] = under
    record["waiting_120_days_or_more"] = over
    # Each field on its own: one row's marker belongs only to the count the source hid.
    if len(rows) == 1:
        if hidden_total:
            record["total_waiting"] = SMALL
        if hidden_under:
            record["waiting_under_120_days"] = SMALL
    elif hidden_total:
        known = sum(row.total or 0 for row in rows)
        record["total_waiting_range"] = [known + hidden_total, known + 4 * hidden_total]
    record["percent_under_120_days"] = round(100 * under / total, 1) if total and under is not None else None
    if faults:
        names = "; ".join(f"{row.district} {row.specialty}" for row in faults[:3])
        record["status"] = f"split at 120 days unknown: the source has an impossible negative count ({names})"
    elif hidden_total or hidden_under:
        if len(rows) == 1:
            hidden = [name for name, count in (("total", hidden_total), ("under-120-day", hidden_under)) if count]
            record["status"] = f"the source shows the {' and '.join(hidden)} count as <5"
        else:
            record["status"] = "partly unknown: the source hides one or more counts under 5"
    else:
        record["status"] = "published"
    if absent:
        record["districts_without_row"] = absent
        record["status"] += f"; leaves out {len(absent)} district(s) with no row in the source"
    return record


def district_regions(rows: list[Row]) -> dict[str, str]:
    return {row.district: row.region for row in rows}


def bounds(record: dict[str, Any]) -> tuple[int, int]:
    """The least and most a total can be, given the counts the source hides."""
    total = record["total_waiting"]
    if total == SMALL:
        return 1, 4
    low, high = record["total_waiting_range"] if total is None else (total, total)
    return low, high


def ranking_warning(records: list[dict[str, Any]], by: str, shown: int) -> str | None:
    """Name the queues that could be longer than one ranked above them, whether or not --limit keeps them.

    Records come longest first by the least each total can be, so only a hidden total can be out of place.
    """
    spans = [bounds(record) for record in records]
    lowest_above = [min((low for low, _ in spans[:min(place, shown)]), default=None) for place in range(len(spans))]
    doubtful = [
        f"{records[place][by]} ({low} to {high}{'' if place < shown else ', not shown'})"
        for place, (low, high) in enumerate(spans)
        if lowest_above[place] is not None and high > lowest_above[place]
    ]
    if not doubtful:
        return None
    return f"RANKING UNCERTAIN: the source hides counts of 1 to 4, so these could rank higher than they do here: {'; '.join(doubtful)}."


def group(kind: str, month: date, rows: list[Row], by: str, fixed: dict[str, str], regions: dict[str, str]) -> list[dict[str, Any]]:
    groups: dict[str, list[Row]] = defaultdict(list)
    for row in rows:
        groups[str(getattr(row, by))].append(row)
    records = [total_rows(kind, month, {**fixed, by: name}, members, regions) for name, members in groups.items()]

    def rank(record: dict[str, Any]) -> tuple[int, str]:
        return (-bounds(record)[0], str(record[by]))

    return sorted(records, key=rank)


def parse_month(text: str) -> date:
    match = re.fullmatch(r"(20[0-9]{2})-(0[1-9]|1[0-2])", text)
    if not match:
        raise SkillError(2, f"month must look like 2026-09, not {text!r}")
    year, month = int(match.group(1)), int(match.group(2))
    return date(year, month, monthrange(year, month)[1])
