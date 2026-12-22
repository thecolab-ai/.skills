"""Statistics rows from the CSV export Police allow on their Tableau workbooks.

Tableau ignores a filter name it does not know and returns national figures, so
the only filter sent is the police district one tested for each workbook, and
the answer is used only if its published total equals that district's total in
the unfiltered table. "All" rows are published totals that overlap the rows
beside them: they are reported as totals and never added up.
"""
from __future__ import annotations

import csv
import io
import json
import re
import unicodedata
import time
from datetime import datetime, timezone
from typing import Any, Callable
from urllib.parse import quote, urlencode

HOST = "https://public.tableau.com"
CRAWL_DELAY = 10  # seconds, from public.tableau.com/robots.txt
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
NATIONAL = "All"

# workbook, (area column, period column, value column) of Table1,
# (category column, period column) of Table2, and the tested district filter.
MEASURES: dict[str, dict[str, Any]] = {
    "victimisations": {
        "workbook": "Victimisations",
        "table1": ("Police District", "Year of Year Month", "Victimisations"),
        "table2": ("ANZSOC Division", "Year of Year Month"),
        "filter": "Police District",
        "counts": "recorded victimisations; one person can be counted more than once",
    },
    "proceedings": {
        "workbook": "OffenderProceedings",
        "table1": ("Police Districts", "Year of Year Month", "Proceedings"),
        "table2": ("ANZSOC Division", "Year of Year Month"),
        "filter": "Police Districts",
        "counts": "Police proceedings against alleged offenders; one person can be counted more than once",
    },
    "demand": {
        "workbook": "DemandandActivity",
        "table1": ("Police District/Region", "Day of Year Month", "Events/Occurrences"),
        "table2": ("Occurrence Type Category", "Month of Year Month"),
        "filter": "Police District/Region",
        "counts": "events and occurrences Police recorded, including those with no offence",
    },
}


class StatisticsError(Exception):
    def __init__(self, message: str, code: int) -> None:
        super().__init__(message)
        self.code = code


def fold(raw: str) -> str:
    plain = "".join(c for c in unicodedata.normalize("NFKD", raw) if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", plain.lower()).strip()


def pick_district(options: list[str], wanted: str) -> str:
    """A district by its own name. "Auckland" is three districts, so part of a name is not enough."""
    def bare(name: str) -> str:
        return re.sub(r"( police)?( district)?$", "", fold(name))

    key = bare(wanted)
    exact = [o for o in options if key and bare(o) == key]
    if len(exact) == 1:
        return exact[0]
    similar = [o for o in options if key and key in fold(o)]
    raise StatisticsError(f"unknown police district '{wanted}'." + (f" Similar: {', '.join(similar)}." if similar else "")
                          + " Available: " + ", ".join(options), 2)


def pick(options: list[str], wanted: str, what: str) -> str:
    """Exact match, then a unique part of a name. Never a guess."""
    key = fold(wanted)
    exact = [o for o in options if fold(o) == key]
    close = exact or [o for o in options if key and key in fold(o)]
    if len(close) == 1:
        return close[0]
    if close:
        raise StatisticsError(f"ambiguous {what} '{wanted}'. Matches: " + ", ".join(close), 2)
    raise StatisticsError(f"unknown {what} '{wanted}'. Available: " + ", ".join(options), 2)


def period(raw: str) -> tuple[int, int | None]:
    """'2025' -> (2025, None); 'Nov2026' -> (2026, 11)."""
    match = re.fullmatch(r"([A-Z][a-z]{2})?(20\d\d)", raw.strip().replace("Sept", "Sep"))
    if not match or (match.group(1) and match.group(1) not in MONTHS):
        raise StatisticsError(f"unexpected period {raw!r} in the Police export", 6)
    return int(match.group(2)), MONTHS.index(match.group(1)) + 1 if match.group(1) else None


def period_name(key: tuple[int, int | None]) -> str:
    return f"{key[0]}-{key[1]:02d}" if key[1] else str(key[0])


def parse_table(text: str, label_column: str, period_column: str, value_column: str) -> dict[str, dict[tuple, int]]:
    """{'Northland': {(2025, None): 13240}}. Refuses anything unexpected."""
    if text.lstrip()[:1] in {"<", "{"}:
        raise StatisticsError("the Police export returned a page instead of CSV", 6)
    reader = csv.DictReader(io.StringIO(text.lstrip("﻿")))
    missing = {label_column, period_column, value_column} - set(reader.fieldnames or [])
    if missing:
        raise StatisticsError(f"the Police export has no column named {', '.join(sorted(missing))}", 6)
    out: dict[str, dict[tuple, int]] = {}
    for row in reader:
        if row[period_column].strip() == NATIONAL:
            continue  # all periods together, including part years: never a period of its own
        label, key = row[label_column].strip(), period(row[period_column])
        raw = (row[value_column] or "").strip()
        if not re.fullmatch(r"\d{1,3}(,\d{3})*|\d+", raw):
            raise StatisticsError(f"unexpected value {raw!r} for {label} {period_name(key)}", 6)
        if key in out.setdefault(label, {}):
            raise StatisticsError(f"{label} {period_name(key)} appears twice in the Police export", 6)
        out[label][key] = int(raw.replace(",", ""))
    if NATIONAL not in out or len(out) < 3:
        raise StatisticsError("the Police export is empty or has no 'All' rows", 6)
    # Used only to notice missing rows; the published 'All' row is what is reported.
    for key, total in out[NATIONAL].items():
        parts = sum(values.get(key, 0) for name, values in out.items() if name != NATIONAL)
        if abs(parts - total) > max(10, total * 0.01):
            raise StatisticsError(f"rows are missing from the Police export for {period_name(key)}", 6)
    return out


class Source:
    """Polite reader for one workbook: fixed views, one request every 10 seconds."""

    def __init__(self, measure: str, fetch: Callable[[str], str], sleep: Callable[[float], None] = time.sleep) -> None:
        self.spec = MEASURES[measure]
        self._fetch, self._sleep, self._started = fetch, sleep, False
        self.urls: list[str] = []
        info = self._get(f"{HOST}/profile/api/single_workbook/{self.spec['workbook']}")
        try:
            details = json.loads(info)
            allowed, published = details["allowDataAccess"], details["lastPublishDate"]
            self.published = datetime.fromtimestamp(int(published) / 1000, timezone.utc)
        except (ValueError, KeyError, TypeError) as exc:
            raise StatisticsError("could not read the Police workbook's settings", 6) from exc
        if allowed is not True:
            raise StatisticsError("Police have turned off data downloads for this workbook", 7)

    def _get(self, url: str) -> str:
        if self._started:
            self._sleep(CRAWL_DELAY)
        self._started = True
        return self._fetch(url)

    def _csv(self, view: str, area: str | None = None) -> str:
        query = ":showVizHome=no"
        if area:
            query += "&" + urlencode({self.spec["filter"]: area}, quote_via=quote, safe="/")
        url = f"{HOST}/views/{self.spec['workbook']}/{view}.csv?{query}"
        self.urls.append(url)
        return self._get(url)

    def areas(self) -> dict[str, dict[tuple, int]]:
        return parse_table(self._csv("Table1"), *self.spec["table1"])

    def categories(self, area: str, expected: dict[tuple, int]) -> dict[str, dict[tuple, int]]:
        """Table2 for one area, accepted only if its totals are that area's totals."""
        table = parse_table(
            self._csv("Table2", None if area == NATIONAL else area), *self.spec["table2"], self.spec["table1"][2]
        )
        if table[NATIONAL] != expected:
            raise StatisticsError(
                f"the Police export did not apply the '{area}' filter (its totals are not {area}'s totals)", 6
            )
        return table

    def coverage(self, key: tuple, keys: list[tuple]) -> str:
        """Say when a year is not a whole year."""
        if key[1]:
            return "month"
        if key == max(keys) and (self.published.year, self.published.month) < (key[0] + 1, 2):
            return "part year to date"
        if key == min(keys):
            return "first year in the data, may be a part year"
        return "full year"


def staleness(published: datetime, now: datetime) -> str | None:
    """Police republish monthly, so an old workbook means something has stopped."""
    days = (now - published).days
    return f"Police last published this workbook {days} days ago; it is normally monthly." if days > 75 else None


def statistics(
    measure: str,
    area: str,
    fetch: Callable[[str], str],
    *,
    offence: str | None = None,
    breakdown: bool = False,
    year: int | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> dict[str, Any]:
    source = Source(measure, fetch, sleep)
    areas = source.areas()
    national = fold(area) in {"all", "new zealand", "nz", "national"}
    name = NATIONAL if national else pick_district([a for a in areas if a != NATIONAL], area)
    totals = areas[name]
    keys = sorted(totals)
    if year is not None:
        keys = [k for k in keys if k[0] == year]
        if not keys:
            years = sorted({k[0] for k in totals})
            raise StatisticsError(f"no data for {year}. Available years: {years[0]} to {years[-1]}", 2)

    chosen: dict[str, dict[tuple, int]] = {}
    if offence or breakdown:
        table = source.categories(name, totals)
        options = [c for c in table if c != NATIONAL]
        chosen = {pick(options, offence, "offence"): {}} if offence else dict.fromkeys(options, {})
        chosen = {category: table[category] for category in chosen}

    shown = "New Zealand" if national else name
    rows = []
    for key in keys:
        base = {
            "area": shown, "measure": measure, "period": period_name(key),
            "coverage": source.coverage(key, sorted(totals)),
        }
        for category, values in chosen.items():
            # Police leave a row out when nothing is published: that is not a zero.
            item = {**base, "category": category, "count": values.get(key)}
            rows.append(item if key in values else {**item, "status": "not_published"})
        if not offence:
            rows.append({**base, "category": "Total (all categories)", "count": totals[key]})
    return {
        "area": shown,
        "measure": measure,
        "counts": source.spec["counts"],
        "workbook_published": source.published.strftime("%Y-%m-%d"),
        "stale": staleness(source.published, datetime.now(timezone.utc)),
        "source_urls": source.urls,
        "rows": rows,
        "total_check": "matches the published total for this area" if chosen else None,
    }
