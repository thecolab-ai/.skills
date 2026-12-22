#!/usr/bin/env python3
"""Find Oranga Tamariki's key data tables workbook and read its published cells as they are."""
from __future__ import annotations

import re
from datetime import date
from html import unescape
from typing import Any
from urllib.parse import urljoin, urlparse

from support import SkillError, fetch, fold, stale_warning
from workbook import Workbook, WorkbookError

HOST = "www.orangatamariki.govt.nz"
PAGE_URL = "https://www.orangatamariki.govt.nz/about-us/information-releases/statistics-about-how-we-work-with-children/"
KNOWN_FILE = "https://www.orangatamariki.govt.nz/assets/Uploads/About-us/Information-releases/stats-about-how-we-work-with-children/Key-data-tables-v2.xlsx"
MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_AGE_DAYS = 430  # the 2024/25 tables appeared about eight weeks after the year ended
ALL_REGIONS = "All regions"
TOTAL = "Total"
ETHNIC_GROUPS = ["Māori", "Māori-Pacific", "Pacific", "NZ Euro/Other", "Not Specified"]

FLOW = "year to 30 June"
# measure: (worksheet, what one count means, population, layout)
MEASURES: dict[str, dict[str, str]] = {
    "reports-of-concern": {
        "sheet": "Total Reports of Concern", "layout": "regions",
        "unit": "reports of concern (count; a child is counted once for each report)",
        "population": "children and young people with a report of concern",
    },
    "reports-of-concern-children": {
        "sheet": "RoC Distinct Summary", "layout": "regions",
        "unit": "children and young people (count; each counted once in the year)",
        "population": "children and young people with at least one report of concern",
    },
    "further-action": {
        "sheet": "Further Action Required Sum", "layout": "regions",
        "unit": "reports needing further action (count; a child is counted once for each report)",
        "population": "children and young people whose report of concern went to assessment or investigation",
    },
    "further-action-children": {
        "sheet": "FAR Distinct Summary", "layout": "regions",
        "unit": "children and young people (count; each counted once in the year)",
        "population": "children and young people with at least one report needing further action",
    },
    "care-fgc": {
        "sheet": "Family Group Conf -C&P", "layout": "regions",
        "unit": "attendances (count; a child is counted once for each conference)",
        "population": "children and young people in a care and protection family group conference",
    },
    "care-fgc-children": {
        "sheet": "Distinct FGCs -C&P", "layout": "regions",
        "unit": "children and young people (count; each counted once in the year)",
        "population": "children and young people in at least one care and protection family group conference",
    },
    "youth-justice-fgc": {
        "sheet": "Family Group Conf - YJ", "layout": "regions",
        "unit": "attendances (count; a young person is counted once for each conference)",
        "population": "young people in a youth justice family group conference",
    },
    "youth-justice-fgc-children": {
        "sheet": "Distinct FGCs - YJ", "layout": "regions",
        "unit": "young people (count; each counted once in the year)",
        "population": "young people in at least one youth justice family group conference",
    },
    "in-care": {
        "sheet": "Custody of the CE", "layout": "regions",
        "unit": "children and young people (count on one day)",
        "population": "children and young people in the care and protection custody of the Chief Executive, excluding those held under short-term warrants",
    },
    "entries-to-care": {
        "sheet": "Total entries to custody", "layout": "years",
        "unit": "entries to care (count; a child is counted once for each entry)",
        "population": "children and young people entering care and protection custody, including warrants",
    },
    "baby-entries-to-care": {
        "sheet": "Distinct entries 0-12mth old", "layout": "years",
        "unit": "babies (count; each counted once in the year)",
        "population": "babies from before birth to 12 months entering care and protection custody, including warrants",
    },
}
# In this block the Māori and Māori-Pacific columns look swapped (159 against 1,658), so they are withheld.
SWAPPED = ("youth-justice-fgc-children", "2013/14", ("Māori", "Māori-Pacific"))

Cell = dict[str, Any]


def value_of(raw: object, where: str) -> tuple[int | None, str]:
    """Keep the source's own marks. Nothing here is ever worked out from another cell."""
    if isinstance(raw, int) and not isinstance(raw, bool) and raw >= 0:
        return raw, "published"
    if raw in ("S", "s"):
        return None, "suppressed by Oranga Tamariki to protect privacy (S)"
    if raw == "-":
        return None, "shown as '-' in the source, which does not say what it means"
    if raw is None:
        return None, "blank in the source; not a zero"
    raise SkillError(6, f"Oranga Tamariki workbook changed: unexpected value {raw!r} at {where}")


def year_of(text: str) -> str | None:
    match = re.search(r"FY\s?(20\d\d)/(?:20)?(\d\d)$", text)
    if match and (int(match.group(1)) + 1) % 100 == int(match.group(2)):
        return f"{match.group(1)}/{match.group(2)}"
    match = re.search(r"as at 30 June (20\d\d)$", text)
    return f"{int(match.group(1)) - 1}/{match.group(1)[2:]}" if match else None


def tidy_region(text: str) -> str:
    name = re.sub(r"\s*/\s*", "/", text.strip())
    name = re.sub(r"^C&P/Other$", "CP/Other", name)
    return re.sub(r" Region$", "", name) if name != "South Island/Greater Wellington Region" else name


def make_cell(measure: str, year: str, raw: object, where: str, region: str = ALL_REGIONS, **split: str) -> Cell:
    value, status = value_of(raw, where)
    if (measure, year) == SWAPPED[:2] and split.get("ethnicity") in SWAPPED[2]:
        value, status = None, "withheld: the source's Māori and Māori-Pacific columns look swapped for this year"
    return {"year": year, "region": region, "split": split, "value": value, "status": status}


def read_regions(book: Workbook, sheet: str, measure: str) -> list[Cell]:
    """Blocks of region rows, each closed by a 'Total FY…' or 'Total as at…' row that names the year."""
    cells: list[Cell] = []
    pending: list[tuple[str, dict[int, object], str]] = []
    awaiting_groups = headed = False
    for number, row in book.rows(sheet):
        where = f"{sheet!r} row {number}"
        first = str(row.get(1, ""))
        if first == "Area":
            if (row.get(2), row.get(3), row.get(8)) != ("Region", "Ethnic Group", TOTAL) or pending:
                raise SkillError(6, f"Oranga Tamariki workbook changed: unexpected columns at {where}")
            awaiting_groups = True
        elif awaiting_groups:
            if [row.get(column) for column in range(3, 8)] != ETHNIC_GROUPS or len(row) != 5:
                raise SkillError(6, f"Oranga Tamariki workbook changed: ethnic groups are {list(row.values())} at {where}")
            awaiting_groups, headed = False, True
        elif set(row) == {1} and not first.startswith(TOTAL):
            if pending:
                raise SkillError(6, f"Oranga Tamariki workbook changed: rows without a year before {where}")
            headed = False
        elif not headed or max(row) > 8:
            raise SkillError(6, f"Oranga Tamariki workbook changed: values without headings at {where}")
        elif first.startswith(TOTAL):
            warrants = first.endswith("(including Warrants)")
            year = year_of(first.removesuffix(" (including Warrants)"))
            if year is None or (not pending and not warrants):
                raise SkillError(6, f"Oranga Tamariki workbook changed: unexpected total row {first!r} at {where}")
            if warrants:
                continue  # a second total on a different basis; see the source notes
            for region, values, origin in [*pending, (ALL_REGIONS, row, where)]:
                for column, name in enumerate([*ETHNIC_GROUPS, TOTAL], 3):
                    cells.append(make_cell(measure, year, values.get(column), origin, region, ethnicity=name))
            pending = []
        else:
            if not isinstance(row.get(2), str):
                raise SkillError(6, f"Oranga Tamariki workbook changed: no region name at {where}")
            pending.append((tidy_region(str(row[2])), row, where))
    if pending:
        raise SkillError(6, f"Oranga Tamariki workbook changed: the last rows of {sheet!r} have no year")
    return cells


def split_kind(columns: list[str]) -> str | None:
    if columns == ETHNIC_GROUPS:
        return "ethnicity"
    if columns[0] == "Pre-birth":
        return "age"
    if columns[0] == "Urgent Entry":
        return "pathway"
    return "region" if columns[0] == "Te Tai Tokerau" else None


def read_years(book: Workbook, sheet: str, measure: str) -> list[Cell]:
    """Blocks with one row a year and one split (ethnic group, age, pathway or region) across."""
    cells: list[Cell] = []
    columns: list[str] = []
    kind: str | None = None
    for number, row in book.rows(sheet):
        where = f"{sheet!r} row {number}"
        first = str(row.get(1, ""))
        if fold(first) == "financial year":
            columns = [str(row.get(column)) for column in range(2, max(row) + 1)]
            kind = split_kind(columns[:-1])
            if columns[-1] != TOTAL or kind is None:
                raise SkillError(6, f"Oranga Tamariki workbook changed: unexpected columns {columns} at {where}")
        elif set(row) == {1}:
            columns, kind = [], None
        else:
            year = year_of(first)
            if year is None or kind is None or max(row) > len(columns) + 1:
                raise SkillError(6, f"Oranga Tamariki workbook changed: unexpected row {first!r} at {where}")
            for column, name in enumerate(columns, 2):
                if kind == "region":
                    region = ALL_REGIONS if name == TOTAL else tidy_region(name)
                    cells.append({**make_cell(measure, year, row.get(column), where, region), "block": kind})
                else:
                    cells.append({**make_cell(measure, year, row.get(column), where, **{kind: name}), "block": kind})
    return cells


def find_file(html: str) -> str:
    links = {urljoin(PAGE_URL, unescape(link)) for link in re.findall(r'href="([^"]+\.xlsx)"', html, re.I)}
    links = {link for link in links if "key-data-tables" in link.lower()}
    if len(links) != 1 or urlparse(next(iter(links))).hostname != HOST:
        raise SkillError(6, f"the statistics page changed: expected one key data tables workbook, found {len(links)}")
    return links.pop()


def load(measure: str, today: date, meta: dict[str, Any]) -> list[Cell]:
    try:
        url = find_file(fetch(PAGE_URL, HOST, max_bytes=5 * 1024 * 1024).decode("utf-8", "replace"))
    except SkillError as exc:
        if exc.code != 4 or exc.retry_after is not None:
            raise
        # The page is refused at times when the file itself is not. Use the last known file and say so.
        url = KNOWN_FILE
        meta.setdefault("warnings", []).append("The statistics page was blocked, so this uses the last known file. There may be a newer one.")
    meta["source_url"], meta["source_page"] = url, PAGE_URL
    spec = MEASURES[measure]
    try:
        book = Workbook(fetch(url, HOST, max_bytes=MAX_FILE_BYTES))
        sheets = {fold(name): name for name in book.sheets}
        sheet = sheets.get(fold(spec["sheet"]))
        if sheet is None:
            raise SkillError(6, f"Oranga Tamariki workbook changed: no worksheet {spec['sheet']!r}")
        cells = (read_regions if spec["layout"] == "regions" else read_years)(book, sheet, measure)
    except WorkbookError as exc:
        raise SkillError(6, str(exc)) from exc
    if not cells:
        raise SkillError(6, f"Oranga Tamariki workbook has no rows for {measure}")
    keys = [(cell["year"], cell["region"], cell.get("block"), *cell["split"].items()) for cell in cells]
    if len(set(keys)) != len(keys):
        raise SkillError(6, f"Oranga Tamariki workbook repeats a year or region for {measure}")
    end = date(int(max(cell["year"] for cell in cells)[:4]) + 1, 6, 30)
    meta["latest_data"] = end.isoformat()
    meta["unit"], meta["population"] = spec["unit"], spec["population"]
    warning = stale_warning(end, MAX_AGE_DAYS, today, "end of the newest year published")
    if warning:
        meta.setdefault("warnings", []).append(warning)
    return cells
