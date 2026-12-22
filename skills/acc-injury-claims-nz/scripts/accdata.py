#!/usr/bin/env python3
"""Find ACC's yearly claims workbooks on data.govt.nz and read their stacked tables."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any
from urllib.parse import urlencode, urlparse

from support import SkillError, fetch, fold, stale_warning
from workbook import Workbook, WorkbookError, excel_date

HOST = "catalogue.data.govt.nz"
API_ROOT = "https://catalogue.data.govt.nz/api/3/action/"
DATASET_ROOT = "https://catalogue.data.govt.nz/dataset/"
MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_AGE_DAYS = 460  # yearly files arrive about five weeks after 30 June
SUPPRESSED = {"<4", "..", "<$"}  # "<$" appears once, as a typing slip for "<4"

# topic: (CKAN package id, words that every table title in the right workbook contains)
TOPICS: dict[str, tuple[str, str]] = {
    "general": ("11029a14-300e-428b-afcb-b44de2bfb10e", ""),
    "sport": ("d992c64b-0baa-41ab-ab00-735aef70652d", "sport injury"),
    "falls": ("80f9d1c1-ab91-425d-8f6d-3105599690dd", "fall"),
    "motor": ("f2cb393c-851e-4786-830e-c1dd10ecbcfe", "road related"),
    "work": ("6be2b660-1453-4e07-bdd7-65f0ff6451d1", "work related"),
    "concussion": ("b7b11929-f2ee-456a-b791-70bc7f492944", "concussion or brain injury"),
}
MEASURES = {"new claims": "claims (count)", "active claims": "claims (count)", "active claim costs": "NZ dollars, excluding GST"}
# Folded source heading: short name used by --by and --across.
DIMENSIONS = {
    "lodgement financial year": "year", "payment financial year": "year",
    "client gender": "gender", "client age": "age", "client age band": "age", "client ethnicity": "ethnicity",
    "accident cause": "cause", "accident scene": "scene", "industry": "industry", "claim fund account": "fund",
    "primary injury diagnosis": "diagnosis", "injury diagnosis": "diagnosis",
    "primary injury site": "site", "primary injury body site": "site", "injury site": "site",
    "accident region": "region", "accident location region": "region",
    "accident territorial authority": "council", "accident location territorial authority": "council", "accident sub region": "council",
    "sport activity": "sport", "sport": "sport", "road agency": "road-agency", "external agency": "road-agency",
}
# ACC's column headings here are shifted one place from Hawke's Bay on, so the dollars sit under the wrong region.
MISLABELLED = ("sport", "active claim costs", "region")


@dataclass
class Table:
    number: int
    title: str
    sheet: str
    measure: str
    by: str
    across: str
    row_heading: str
    column_heading: str
    columns: dict[int, str]
    rows: list[tuple[str, dict[int, object]]] = field(default_factory=list)
    problem: bool = False


def _api(action: str, params: dict[str, str]) -> Any:
    raw = fetch(f"{API_ROOT}{action}?{urlencode(params)}", HOST, max_bytes=5 * 1024 * 1024)
    try:
        payload = json.loads(raw)
    except ValueError as exc:
        raise SkillError(6, "data.govt.nz did not return JSON") from exc
    if not isinstance(payload, dict) or payload.get("success") is not True:
        raise SkillError(6, "data.govt.nz reported a failed lookup")
    return payload.get("result")


def _describe(package: dict[str, Any], topic: str) -> dict[str, Any]:
    """The one workbook in a package, plus its licence and update date."""
    try:
        files = [r for r in package["resources"] if urlparse(r["url"]).path.lower().endswith(".xlsx")]
        owner = package["organization"]["name"]
        if package["id"] != TOPICS[topic][0] or owner != "accident-compensation-corporation" or len(files) != 1:
            raise SkillError(6, f"the data.govt.nz entry for ACC {topic} claims changed: expected one ACC workbook, found {len(files)}")
        return {
            "topic": topic,
            "title": str(package["title"]).strip(),
            "file_url": files[0]["url"],
            "file_updated": str(files[0].get("last_modified") or package["metadata_modified"])[:10],
            "licence": package.get("license_title") or "not stated",
            "dataset_page": DATASET_ROOT + str(package["name"]),
        }
    except (KeyError, TypeError) as exc:
        raise SkillError(6, f"the data.govt.nz entry for ACC {topic} claims has a changed format") from exc


def list_datasets() -> list[dict[str, Any]]:
    wanted = {package_id: topic for topic, (package_id, _) in TOPICS.items()}
    result = _api("package_search", {"fq": f"id:({' OR '.join(wanted)})", "rows": "20"})
    packages = result.get("results") if isinstance(result, dict) else None
    if not isinstance(packages, list):
        raise SkillError(6, "data.govt.nz search has a changed format")
    found = {wanted[p["id"]]: _describe(p, wanted[p["id"]]) for p in packages if isinstance(p, dict) and p.get("id") in wanted}
    if set(found) != set(TOPICS):
        raise SkillError(6, f"data.govt.nz no longer lists: {', '.join(sorted(set(TOPICS) - set(found)))}")
    return [found[topic] for topic in TOPICS]


def _new_table(sheet: str, title: str) -> Table:
    match = re.match(r"Table (\d+):\s*(.+)", title)
    kind = re.match(r"(new claims|active claims|active costs?)\b", sheet.lower())
    if not match or not kind:
        raise SkillError(6, f"ACC workbook changed: unexpected table {title[:60]!r} on sheet {sheet!r}")
    measure = "active claim costs" if "cost" in kind.group(1) else kind.group(1)
    if match.group(2).lower().startswith("cost") != (measure == "active claim costs"):
        raise SkillError(6, f"ACC workbook changed: sheet {sheet!r} and its title disagree: {title[:60]!r}")
    return Table(int(match.group(1)), match.group(2), sheet, measure, "", "", "", "", {})


def read_tables(book: Workbook, topic: str) -> list[Table]:
    """Each sheet stacks blocks of: title, column heading, row heading and column names, rows."""
    tables: list[Table] = []
    try:
        for sheet in book.sheets:
            if sheet in ("Cover sheet", "Variables"):
                continue
            table: Table | None = None
            for number, cells in book.rows(sheet):
                where = f"{sheet!r} row {number}"
                label = cells.get(2)
                if isinstance(label, str) and label.startswith("Table "):
                    table = _new_table(sheet, label)
                    tables.append(table)
                elif table is None:
                    raise SkillError(6, f"ACC workbook changed: unexpected text before the first table at {where}")
                elif not table.column_heading:
                    if set(cells) != {3} or not isinstance(cells[3], str):
                        raise SkillError(6, f"ACC workbook changed: no column heading at {where}")
                    table.column_heading = cells[3]
                    table.across = DIMENSIONS.get(fold(cells[3]), "")
                elif not table.row_heading:
                    columns = {k: str(v) for k, v in cells.items() if k > 2}
                    if not isinstance(label, str) or not columns or sorted(columns) != list(range(3, 3 + len(columns))):
                        raise SkillError(6, f"ACC workbook changed: no column names at {where}")
                    table.row_heading, table.columns = label, columns
                    table.by = DIMENSIONS.get(fold(label), "")
                    if not table.by or not table.across:
                        raise SkillError(6, f"ACC workbook changed: unknown heading {label!r} by {table.column_heading!r} on {sheet!r}")
                    if table.across == "year" and not all(re.fullmatch(r"20\d\d/\d\d", c) for c in columns.values()):
                        raise SkillError(6, f"ACC workbook changed: year columns are {list(columns.values())[:3]} on {sheet!r}")
                else:
                    values = {k: v for k, v in cells.items() if k > 2}
                    bad = [v for v in values.values() if isinstance(v, str) and v not in SUPPRESSED]
                    if not isinstance(label, str) or bad or not set(values) <= set(table.columns):
                        raise SkillError(6, f"ACC workbook changed: unexpected cell at {where}: {bad[:1] or label!r}")
                    table.rows.append((label, values))
    except WorkbookError as exc:
        raise SkillError(6, str(exc)) from exc
    words = TOPICS[topic][1]
    if any(words not in table.title.lower() for table in tables):
        raise SkillError(6, f"the file listed for ACC {topic} claims is about something else")
    for measure in MEASURES:
        have = {t.by for t in tables if t.measure == measure and t.across == "year" and t.rows}
        if not {"gender", "age", "region"} <= have:
            raise SkillError(6, f"ACC workbook changed: yearly {measure} by gender, age and region are not all there")
    wrong_regions = topic == MISLABELLED[0] or not region_costs_agree(tables)
    for table in tables:
        table.problem = wrong_regions and (table.measure, table.across) == MISLABELLED[1:]
    return tables


def region_costs_agree(tables: list[Table]) -> bool:
    """Region columns must add to ACC's own yearly region costs, which carry the right names."""
    costs = {(t.by, t.across): t for t in tables if t.measure == "active claim costs"}
    split, yearly = costs.get(("gender", "region")), costs[("region", "year")]
    if split is None:
        return True
    newest = max(yearly.columns, key=lambda column: yearly.columns[column])
    expected = {fold(label): values.get(newest) for label, values in yearly.rows}
    for column, name in split.columns.items():
        total = sum(v for _, values in split.rows if isinstance(v := values.get(column), (int, float)))
        target = expected.get(fold(name))
        if not isinstance(target, (int, float)) or abs(total - target) > 0.01 * target:
            return False
    return True


def period_of(table: Table) -> tuple[str, date]:
    match = re.search(r"between (\d{1,2} \w+ \d{4}) and (30 June (\d{4}))", table.title)
    if not match:
        raise SkillError(6, f"ACC workbook changed: no period in the title of table {table.number}")
    return f"{match.group(1)} to {match.group(2)}", date(int(match.group(3)), 6, 30)


def load(topic: str, today: date, meta: dict[str, Any]) -> list[Table]:
    dataset = _describe(_api("package_show", {"id": TOPICS[topic][0]}), topic)
    try:
        book = Workbook(fetch(dataset["file_url"], HOST, max_bytes=MAX_FILE_BYTES))
        cover = [str(v) for _, cells in book.rows("Cover sheet") for v in cells.values()]
        serials = [v for _, cells in book.rows("Cover sheet") if cells.get(2) == "Extraction date:" for k, v in cells.items() if k > 2]
    except WorkbookError as exc:
        raise SkillError(6, str(exc)) from exc
    tables = read_tables(book, topic)
    end = max(period_of(table)[1] for table in tables)
    meta["source_url"] = dataset["file_url"]
    meta["dataset_page"] = dataset["dataset_page"]
    meta["licence"] = dataset["licence"]
    meta["latest_data"] = f"year ended {end.isoformat()}"
    extracted = excel_date(serials[0]) if serials else None
    meta["extracted_on"] = extracted.isoformat() if extracted else "unknown"
    meta["population"] = "accepted ACC claims; " + " ".join(
        line.lstrip("- ") for line in cover if re.match(r"- (Accredited employer|Public Health Acute)", line)
    ).split(" These costs are for")[0]
    warning = stale_warning(end, MAX_AGE_DAYS, today, "end of the newest year in the file")
    if warning:
        meta.setdefault("warnings", []).append(warning)
    return tables
