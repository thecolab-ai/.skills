"""Reads the time series behind the numbered figures in the Commission's 'figures and data' workbooks.

A figure starts at a row with 'Figure 2.7' in column A and its title in column B. Under it, a row of years or dates gives the
periods, and each later row is a label followed by values. Dashboards also name an indicator, with its unit, above its rows.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from common import number, tidy
from xlsx import CellError, as_date, column_number

UNIT = re.compile(r"\(([^()]*(?:\([^()]*\)[^()]*)*)\)\s*$")


@dataclass
class Series:
    figure: str
    title: str
    sheet: str
    row: int
    indicator: str | None
    unit: str | None
    label: str
    points: dict[str, float]
    provisional: set[str] = field(default_factory=set)
    blanks: int = 0
    notes: list[str] = field(default_factory=list)


def periods(cells: dict[str, object]) -> dict[str, str] | None:
    """{column: '2024' or '2024-06'} when a row holds only a run of years, or of year-end or month-end dates."""
    pairs = [(column, value) for column, value in cells.items() if isinstance(value, float)]
    # Some rows start a second run of years for another chart. Only the first run belongs to the values below.
    end = next((i for i in range(1, len(pairs)) if pairs[i][1] <= pairs[i - 1][1]), len(pairs))
    if end < len(pairs) and not all(value.is_integer() and 1980 <= value <= 2100 for _, value in pairs):
        return None
    pairs = pairs[:end]
    if len(pairs) < 3:
        return None
    values = [value for _, value in pairs]
    steps = [b - a for a, b in zip(values, values[1:])]
    labelled = any(isinstance(v, str) and column_number(c) == column_number(pairs[0][0]) - 1 for c, v in cells.items())
    if all(value.is_integer() and 1980 <= value <= 2100 for value in values) and min(steps) > 0 and (max(steps) == 1 or not labelled):
        return {column: str(int(value)) for column, value in pairs}
    days = [as_date(value) for value in values]
    if None in days or not all(value.is_integer() for value in values):
        return None
    if all(step in (365, 366) for step in steps):
        return {column: str(day.year) for (column, _), day in zip(pairs, days)}
    if all(28 <= step <= 31 for step in steps):
        return {column: day.isoformat()[:7] for (column, _), day in zip(pairs, days)}
    return None


def unit_of(text: str) -> str | None:
    found = UNIT.search(tidy(text))
    return found[1].strip() if found else None


def read(sheet: str, rows: dict[int, dict[str, object]], last_actual: int) -> tuple[list[Series], list[str]]:
    """Every labelled series on a sheet, and what was left out because the workbook contradicts itself.

    `last_actual` is the year the report came out: a row labelled as measured cannot run past it.
    """
    found: list[Series] = []
    skipped: list[str] = []
    figure = title = ""
    header: dict[str, str] | None = None
    unit = indicator = None
    flags: dict[str, str] = {}
    for row in sorted(rows):
        cells = rows[row]
        start = re.match(r"Figure \d+(?:\.\d+)?", tidy(cells.get("A", "")))
        if start:
            figure, title = start[0], tidy(cells.get("B", ""))
            header, unit, indicator, flags = None, None, None, {}
            continue
        if not figure:
            continue
        texts = {c: tidy(v) for c, v in cells.items() if isinstance(v, str) and not isinstance(v, CellError) and tidy(v)}
        new_header = periods(cells)
        first = min((column_number(c) for c in new_header), default=0) if new_header else 0
        names = [(column_number(c), t) for c, t in texts.items()]
        if new_header:
            header = new_header
            beside = [(position, text) for position, text in names if position < first]
            if beside and unit_of(beside[0][1]):
                unit = unit_of(beside[0][1])
                if beside[0][0] < first - 1:  # a dashboard indicator that shares its row with the dates
                    indicator = beside[0][1]
            elif beside and beside[0][1] == "Ha":
                unit = "ha"
            continue
        values = {c: v for c, v in cells.items() if isinstance(v, float)}
        errors = sum(isinstance(v, CellError) for v in cells.values())
        if not values and not errors:
            if len(names) == 1 and unit_of(names[0][1]) or (len(names) > 1 and unit_of(names[0][1]) and all(t == "Provisional" for _, t in names[1:])):
                unit = unit_of(names[0][1])
                indicator = names[0][1] if names[0][0] == 8 else indicator  # dashboards name indicators in column H
                flags = {c: t for c, t in texts.items() if t == "Provisional"}
            continue
        if header is None:
            continue
        left = min(column_number(c) for c in header)
        label = next((t for p, t in names if p == left - 1), "")
        above = next((t for p, t in names if p == left - 2), "")
        if above and unit_of(above) and not label:
            if all(1980 <= v <= 60_000 and v.is_integer() for v in values.values()):
                header = None  # dates this reader does not understand: never pair the next rows with older ones
            indicator, unit = above, unit_of(above)
            skipped.append(f"{sheet} row {row} ({figure}, {above}): values beside the indicator's name, with no series label")
            continue
        if not label or label.startswith("<") or re.search(r"\brange$", label, re.I):
            continue  # unlabelled rows and ranges only position shapes on the published chart
        points = {header[c]: number(v) for c, v in values.items() if c in header}
        series = Series(figure, title, sheet, row, indicator, unit, label, points, {header[c] for c in flags if c in header}, errors)
        if re.fullmatch(r"measured|actual|.*\(measured\)", label, re.I):
            tail = []
            for period in reversed(points):
                if points[period] != 0:
                    break
                tail.append(period)
            if tail and int(tail[0][:4]) > last_actual and len(tail) < len(points):
                for period in tail:
                    del points[period]
                series.notes.append(f"zeros stored for {tail[-1]} to {tail[0]} are placeholders and are left out")
            late = [p for p in points if int(p[:4]) > last_actual]
            if late:
                skipped.append(f"{sheet} row {row} ({figure}, {indicator or title}): labelled {label!r} but holds values up to {max(late)}")
                continue
        elif re.search(r"projection|plan|path|\bWAM\b", label, re.I):
            lead = []
            for period, value in points.items():
                if value != 0:
                    break
                lead.append(period)
            if lead and len(lead) < len(points):
                for period in lead:
                    del points[period]
                series.notes.append(f"zeros stored for {lead[0]} to {lead[-1]} are placeholders and are left out")
        if any(isinstance(v, CellError) and v != "#N/A" and c in header for c, v in cells.items()):
            skipped.append(f"{sheet} row {row} ({figure}, {indicator or title}, {label}): unreadable spreadsheet cells")
        found.append(series)
    return found, skipped
