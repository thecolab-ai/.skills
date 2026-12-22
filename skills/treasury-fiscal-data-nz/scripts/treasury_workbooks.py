"""Parse Treasury publication resources and fiscal forecast workbooks."""

from __future__ import annotations

import io
import math
import re
import xml.etree.ElementTree as ET
import zipfile
from html import unescape
from urllib.parse import urljoin, urlparse

XLSX_MAIN_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
XLSX_NS = {"a": XLSX_MAIN_NS}
XLSX_REL_ATTR = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"


class InvalidInputError(ValueError):
    """Caller supplied an invalid CLI input."""


class ComparisonError(ValueError):
    """The requested publications cannot be compared without guessing."""


def _col_to_index(letters: str) -> int:
    index = 0
    for ch in letters:
        index = index * 26 + (ord(ch) - ord("A") + 1)
    return index - 1


def _index_to_col(index: int) -> str:
    n = index + 1
    out = []
    while n > 0:
        n, rem = divmod(n - 1, 26)
        out.append(chr(ord("A") + rem))
    return "".join(reversed(out))


def _cell_coordinate(row: int, column: int) -> str:
    return f"{_index_to_col(column - 1)}{row}"


def _parse_cell_value(cell: ET.Element, shared: list[str]) -> object:
    cell_type = cell.attrib.get("t")
    if cell_type == "inlineStr":
        return "".join(node.text or "" for node in cell.iter(f"{{{XLSX_MAIN_NS}}}t"))
    value_node = cell.find(f"{{{XLSX_MAIN_NS}}}v")
    if value_node is None or value_node.text is None:
        return None
    raw = value_node.text
    if cell_type == "s":
        index = int(raw)
        if not 0 <= index < len(shared):
            raise ValueError(f"shared string index out of range: {index}")
        return shared[index]
    if cell_type in {"str", "e"}:
        return raw
    if cell_type == "b":
        return raw == "1"
    try:
        parsed = float(raw)
    except ValueError:
        return raw
    if not math.isfinite(parsed):
        raise ValueError(f"Treasury workbook cell has a non-finite numeric value: {raw!r}")
    return int(parsed) if parsed.is_integer() and "." not in raw and "e" not in raw.lower() else parsed


class _StdlibSheet:
    def __init__(self, title: str, rows: list[list[object]]) -> None:
        self.title = title
        self._rows = rows
        self.max_row = len(rows)
        self.max_column = max((len(row) for row in rows), default=0)

    def iter_rows(
        self,
        *,
        min_row: int = 1,
        max_row: int | None = None,
        max_col: int | None = None,
        values_only: bool = True,
    ):
        end = len(self._rows) if max_row is None else min(len(self._rows), max_row)
        width = max_col if max_col is not None else self.max_column
        for row in self._rows[min_row - 1 : end]:
            if width:
                yield tuple(row[:width]) + (None,) * max(0, width - len(row))
            else:
                yield tuple(row)


class _StdlibWorkbook:
    def __init__(self, body: bytes) -> None:
        self._zf = zipfile.ZipFile(io.BytesIO(body))
        self._shared: list[str] | None = None
        wb = ET.fromstring(self._zf.read("xl/workbook.xml"))
        rels = ET.fromstring(self._zf.read("xl/_rels/workbook.xml.rels"))
        relmap = {
            rel.attrib["Id"]: rel.attrib["Target"]
            for rel in rels
            if "Id" in rel.attrib and "Target" in rel.attrib
        }
        self._paths: dict[str, str] = {}
        self.sheetnames: list[str] = []
        for sheet in wb.findall("a:sheets/a:sheet", XLSX_NS):
            name = sheet.attrib.get("name", "")
            target = relmap.get(sheet.attrib.get(XLSX_REL_ATTR, ""), "")
            if not name or not target:
                continue
            path = (
                target.lstrip("/")
                if target.startswith("/")
                else (target if target.startswith("xl/") else "xl/" + target.lstrip("/"))
            )
            self.sheetnames.append(name)
            self._paths[name] = path
        self._cache: dict[str, _StdlibSheet] = {}

    def _shared_strings(self) -> list[str]:
        if self._shared is None:
            self._shared = []
            if "xl/sharedStrings.xml" in self._zf.namelist():
                root = ET.fromstring(self._zf.read("xl/sharedStrings.xml"))
                for si in root.findall("a:si", XLSX_NS):
                    self._shared.append(
                        "".join(t.text or "" for t in si.iter(f"{{{XLSX_MAIN_NS}}}t"))
                    )
        return self._shared

    def __getitem__(self, name: str) -> _StdlibSheet:
        if name not in self._cache:
            shared = self._shared_strings()
            rows: list[list[object]] = []
            max_row_seen = 0
            with self._zf.open(self._paths[name]) as handle:
                for _event, elem in ET.iterparse(handle, events=("end",)):
                    if elem.tag != f"{{{XLSX_MAIN_NS}}}row":
                        continue
                    row_num = int(elem.attrib.get("r", max_row_seen + 1))
                    while len(rows) < row_num - 1:
                        rows.append([])
                    row_vals: list[object] = []
                    col_cursor = 0
                    for cell in elem:
                        if cell.tag != f"{{{XLSX_MAIN_NS}}}c":
                            continue
                        ref = cell.attrib.get("r", "")
                        match = re.match(r"([A-Z]+)", ref)
                        col_idx = _col_to_index(match.group(1)) if match else col_cursor
                        while len(row_vals) < col_idx:
                            row_vals.append(None)
                        row_vals.append(_parse_cell_value(cell, shared))
                        col_cursor = col_idx + 1
                    rows.append(row_vals)
                    max_row_seen = row_num
                    elem.clear()
            self._cache[name] = _StdlibSheet(name, rows)
        return self._cache[name]

    @property
    def worksheets(self) -> list[_StdlibSheet]:
        return [self[name] for name in self.sheetnames]

    def close(self) -> None:
        self._zf.close()


def _open_workbook(body: bytes) -> _StdlibWorkbook:
    try:
        return _StdlibWorkbook(body)
    except (zipfile.BadZipFile, KeyError, ET.ParseError, ValueError) as exc:
        raise ValueError(f"Treasury workbook could not be opened: {exc}") from exc


def normalise_query(query: str, *, vote_only: bool = False) -> str:
    normal = _normalise(query)
    if vote_only and normal.startswith("vote "):
        normal = normal[5:].strip()
    elif vote_only and normal == "vote":
        normal = ""
    if not normal:
        label = "Appropriation query" if vote_only else "Query"
        raise InvalidInputError(f"{label} must not be empty")
    return normal


def clean(value: str) -> str:
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", value)).split())


def _normalise(value: object) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", str(value or "").casefold()))


def parse_resources(html: str, source_url: str, retrieved_at: str) -> list[dict[str, str]]:
    host = urlparse(source_url).hostname
    rows = []
    for href, body in re.findall(r'<a\b[^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', html, re.I | re.S):
        url = urljoin(source_url, unescape(href))
        title = clean(body)
        parsed = urlparse(url)
        path = parsed.path.lower()
        if parsed.hostname != host or not title:
            continue
        if parsed.fragment or url.rstrip("/") == source_url.rstrip("/"):
            continue
        if _normalise(title) in {"skip to main content", "skip to navigation"}:
            continue
        filename = path.rsplit("/", 1)[-1]
        file_format = filename.rsplit(".", 1)[-1] if "." in filename else "html"
        if file_format not in {"xlsx", "xls", "csv", "pdf"} and "/publications/" not in path:
            continue
        rows.append(
            {
                "title": title,
                "format": file_format,
                "url": url,
                "source_url": source_url,
                "retrieved_at": retrieved_at,
            }
        )
    rows = list({row["url"]: row for row in rows}.values())
    if not rows:
        raise ValueError("Treasury publication page contained no recognisable resources")
    return rows


def parse_publications(html: str, source_url: str, retrieved_at: str) -> list[dict[str, str]]:
    host = urlparse(source_url).hostname
    rows = []
    for href, body in re.findall(r'<a\b[^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', html, re.I | re.S):
        url = urljoin(source_url, unescape(href))
        title = clean(body)
        path = urlparse(url).path
        if urlparse(url).hostname != host or "/publications/" not in path or not title:
            continue
        rows.append(
            {
                "title": title,
                "url": url,
                "slug": path.rstrip("/").split("/")[-1],
                "source_url": source_url,
                "retrieved_at": retrieved_at,
                "provenance": "Treasury forecasts catalogue",
            }
        )
    rows = list({row["url"]: row for row in rows}.values())
    if not rows:
        raise ValueError("Treasury forecasts catalogue contained no publication links")
    return rows


def primary_forecast_publications(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    """Return primary EFU releases in the official catalogue's newest-first order."""

    title_pattern = re.compile(
        r"^(?:budget|half year|pre election) economic and fiscal update 20\d{2}$"
    )
    output = []
    for row in rows:
        normal_title = _normalise(row["title"])
        if (
            not urlparse(row["url"]).path.startswith("/publications/efu/")
            or not title_pattern.fullmatch(normal_title)
        ):
            continue
        year_match = re.search(r"\b(20\d{2})\b", row["title"])
        kind = (
            "BEFU" if normal_title.startswith("budget ")
            else "HYEFU" if normal_title.startswith("half year ")
            else "PREFU"
        )
        output.append(
            {
                **row,
                "publication_kind": kind,
                "publication_year": int(year_match.group(1)) if year_match else None,
            }
        )
    return output


# Retain the private name for callers created before the public catalogue helper.
_primary_forecast_publications = primary_forecast_publications


def resolve_publication(rows: list[dict[str, str]], query: str) -> dict[str, str] | None:
    """Resolve a unique primary EFU publication, excluding supplements and models."""

    candidates = primary_forecast_publications(rows)
    raw_query = query.strip()
    path_slug = urlparse(raw_query).path.rstrip("/").split("/")[-1] if "/" in raw_query else raw_query
    normal_query = _normalise(path_slug.replace("-", " "))
    aliases = {
        "befu": "budget economic and fiscal update",
        "hyefu": "half year economic and fiscal update",
        "prefu": "pre election economic and fiscal update",
    }
    tokens = normal_query.split()
    expanded = " ".join(aliases.get(token, token) for token in tokens)

    exact = [
        row
        for row in candidates
        if expanded in {_normalise(row["title"]), _normalise(row["slug"].replace("-", " "))}
    ]
    if len(exact) == 1:
        return exact[0]
    if len(exact) > 1:
        return None

    wanted = expanded.split()
    matches = [
        row
        for row in candidates
        if wanted and all(token in _normalise(f"{row['title']} {row['slug']}").split() for token in wanted)
    ]
    return matches[0] if len(matches) == 1 else None


def select_charts_workbook(resources: list[dict[str, str]]) -> dict[str, str]:
    """Select the unique Charts and Data workbook from an EFU publication page."""

    matches = [
        row
        for row in resources
        if row["format"] == "xlsx"
        and (
            "charts and data" in _normalise(row["title"])
            or "charts data" in _normalise(urlparse(row["url"]).path)
        )
    ]
    if len(matches) != 1:
        raise ComparisonError(
            f"Expected one official Charts and Data workbook, found {len(matches)}."
        )
    return matches[0]


def _measure_definition(label: str) -> tuple[str, str]:
    normal_label = clean(label)
    if _normalise(normal_label) == "of gdp":
        raise ComparisonError("A standalone % of GDP row is ambiguous without its parent measure.")

    base = re.sub(r"\s*\([^)]*\)\s*$", "", normal_label).strip()
    lower = normal_label.casefold()
    if "$billions" in lower:
        unit = "NZD billion"
    elif "% of gdp" in lower:
        unit = "percent of GDP"
    elif "%" in normal_label or "rate" in lower:
        unit = "percent"
    else:
        raise ComparisonError(f"Cannot determine a stable unit from indicator label: {normal_label}")
    return base, unit


def parse_key_indicators(
    body: bytes,
    publication: dict[str, str],
    workbook_url: str,
    retrieved_at: str,
) -> list[dict[str, object]]:
    """Parse the compact key-indicator table used consistently across EFU workbooks."""

    workbook = _open_workbook(body)

    # PREFU 2026 moved the summary to Table 2; identify its title, never its
    # position. Only a unique, explicitly titled summary is accepted.
    candidates = []
    for name in workbook.sheetnames:
        if not re.fullmatch(r"Table \d+", name.strip()):
            continue
        sheet = workbook[name]
        preview = list(sheet.iter_rows(min_row=1, max_row=8, max_col=30, values_only=True))
        if any(re.fullmatch(r"table \d+(?: \d+)? key economic and fiscal indicators\d*",
                            _normalise(value)) for row in preview for value in row):
            candidates.append(sheet)
    if len(candidates) != 1:
        raise ValueError(f"Treasury workbook must contain one explicitly titled key economic and fiscal indicators table; found {len(candidates)}")
    sheet = candidates[0]
    if sheet.max_row > 100 or sheet.max_column > 30:
        raise ValueError("Treasury key-indicator summary exceeds the supported bounds")
    rows = list(sheet.iter_rows(values_only=True))

    def year_value(value):
        text = clean(str(value or ""))
        return int(text) if re.fullmatch(r"20\d{2}|21\d{2}|2200", text) else None

    def year_basis(value):
        return _normalise(value) in {"year ending 30 june", "years ending 30 june"}

    header_indices = [index for index, row in enumerate(rows[:-1])
                      if sum(year_value(value) is not None for value in row) >= 2
                      and any(year_basis(value) for value in (*row, *rows[index + 1]))]
    if len(header_indices) != 1:
        raise ValueError("Treasury key-indicator year and forecast headers changed")
    header_index = header_indices[0]
    years = [year_value(value) for value in rows[header_index]]
    if len([year for year in years if year]) != len({year for year in years if year}):
        raise ValueError("Treasury key-indicator summary contains duplicate years")
    statuses = rows[header_index + 1]
    label_column = next(index for row in rows[header_index:header_index + 2]
                        for index, value in enumerate(row) if year_basis(value))

    def numeric_value(value):
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            number = float(value)
        else:
            text = clean(str(value or ""))
            if not text or text in {"-", "–", "…"}:
                return None
            if not re.fullmatch(r"-?\d+(?:\.\d+)?|\(\d+(?:\.\d+)?\)", text):
                raise ValueError(f"Treasury indicator has an unsupported numeric value: {text!r}")
            number = -float(text[1:-1]) if text.startswith("(") else float(text)
        if not math.isfinite(number):
            raise ValueError("Treasury indicator has a non-finite numeric value")
        return number

    def forecast_status(value, measure, year):
        status = clean(str(value or "")).casefold()
        if status in {"actual", "forecast"}:
            return status
        match = re.fullmatch(r"forecast(\d+)", status)
        if not match:
            raise ValueError(f"Treasury indicator has an unsupported forecast status: {status!r}")
        notes = [clean(str(row[col + 1])) for row in rows
                 for col, cell in enumerate(row[:-1]) if str(cell) == match.group(1)]
        if len(notes) != 1:
            raise ValueError("Treasury forecast status footnote could not be resolved")
        note = _normalise(notes[0])
        if ("fiscal measures" not in note or "unaudited actual results" not in note
                or "unemployment rate and cpi inflation" not in note or "actual" not in note):
            raise ValueError("Treasury forecast status footnote changed; refusing to guess")
        note_year = re.search(r'fiscal measures for the (20\d{2}) fiscal year', note)
        if not note_year or int(note_year[1]) != year:
            raise ValueError('Treasury forecast status footnote year does not match the column')
        actual_measures = {"unemployment rate", "cpi inflation", "obegalx", "obegal",
                           "net core crown debt", "net worth attributable to the crown"}
        if measure in actual_measures:
            return "actual"
        if measure in {"real production gdp", "current account balance"}:
            return "forecast"
        raise ValueError("Treasury status footnote refers to an unrecognised measure; refusing to guess")

    seen_measures: set[str] = set()
    records: list[dict[str, object]] = []
    for row_index, row in enumerate(rows[header_index + 2 :], start=header_index + 3):
        label = clean(str(row[label_column] or "")) if label_column < len(row) else ""
        if _normalise(label) == "notes":
            break
        if not label:
            continue
        if label.startswith("("):
            # Unit continuation belongs to the preceding numeric row.
            continue
        next_index = row_index
        if next_index < len(rows) and label_column < len(rows[next_index]):
            continuation = clean(str(rows[next_index][label_column] or ""))
            if continuation.startswith("(") and continuation.endswith(")"):
                label = f"{label} {continuation}"
        try:
            measure, unit = _measure_definition(label)
        except ComparisonError as exc:
            if label == "% of GDP":
                continue
            raise exc
        measure_key = _normalise(measure)
        if measure_key in seen_measures:
            raise ComparisonError(f"Indicator definition is ambiguous within key-indicator summary: {measure}")
        seen_measures.add(measure_key)

        for column_index, year in enumerate(years, start=1):
            if year is None or column_index > len(row):
                continue
            value = numeric_value(row[column_index - 1])
            if value is None:
                continue
            status = forecast_status(statuses[column_index - 1], measure_key, year)
            cell = _cell_coordinate(row_index, column_index)
            records.append(
                {
                    "measure": measure,
                    "measure_key": measure_key,
                    "definition": label,
                    "unit": unit,
                    "period": f"{year:04d}-06-30",
                    "period_label": str(year),
                    "period_basis": "Year ending 30 June",
                    "forecast_status": status,
                    "value": value,
                    "publication_title": publication["title"],
                    "publication_url": publication["url"],
                    "workbook_url": workbook_url,
                    "sheet": sheet.title,
                    "row": row_index,
                    "column": column_index,
                    "cell": cell,
                    "source_url": workbook_url,
                    "retrieved_at": retrieved_at,
                    "provenance": f"{sheet.title}!{cell}",
                }
            )
    if not records:
        raise ValueError("Treasury summary contained no comparable key-indicator values")
    return records


# Labels Treasury has reworded without changing the measure. Add a pair only after checking
# the publications; anything not listed here is reported as not compared, never matched.
# CPI: every update publishes the June-quarter annual change (2025 actual is 2.7 in all three
# 2025-26 updates); the pre-election update only spelled the quarter out.
RENAMED_DEFINITIONS = (
    frozenset({"CPI inflation (annual % change)", "CPI inflation (annual % change, June quarter)"}),
)


def align_definitions(
    before: list[dict[str, object]], after: list[dict[str, object]]
) -> tuple[list[str], list[dict[str, object]]]:
    """Return comparable measure keys and, separately, each indicator that was left out and why."""

    def by_measure(records: list[dict[str, object]]) -> dict[str, dict[str, object]]:
        definitions: dict[str, dict[str, object]] = {}
        for record in records:
            key = str(record["measure_key"])
            current = definitions.setdefault(
                key,
                {
                    "definition": record["definition"],
                    "unit": record["unit"],
                    "period_basis": record["period_basis"],
                },
            )
            if any(current[field] != record[field] for field in ("definition", "unit", "period_basis")):
                raise ComparisonError(f"Indicator definition is internally ambiguous: {record['measure']}")
        return definitions

    before_definitions = by_measure(before)
    after_definitions = by_measure(after)

    def actuals(records: list[dict[str, object]], key: str) -> dict[str, object]:
        return {
            str(row["period"]): row["value"]
            for row in records
            if row["measure_key"] == key and row["forecast_status"] == "actual"
        }

    shared: list[str] = []
    not_compared: list[dict[str, object]] = []
    for key in sorted(set(before_definitions) | set(after_definitions)):
        left = before_definitions.get(key)
        right = after_definitions.get(key)
        if left is None or right is None:
            reason = f"published only in the {'later' if left is None else 'earlier'} publication"
        elif left == right:
            shared.append(key)
            continue
        elif (
            frozenset({left["definition"], right["definition"]}) in RENAMED_DEFINITIONS
            and left["unit"] == right["unit"]
            and left["period_basis"] == right["period_basis"]
        ):
            old, new = actuals(before, key), actuals(after, key)
            if all(old[period] == new[period] for period in set(old) & set(new)):
                shared.append(key)
                continue
            reason = "known rename, but the published actuals differ between the two publications"
        else:
            reason = "definition, unit or period basis changed"
        not_compared.append(
            {
                "measure_key": key,
                "reason": reason,
                "from_definition": left and left["definition"],
                "to_definition": right and right["definition"],
            }
        )
    return shared, not_compared


def without_shared_forecast(
    before: list[dict[str, object]], after: list[dict[str, object]]
) -> list[dict[str, object]]:
    """Comparable indicators that still give no row, because no forecast period is in both publications."""

    def forecasts(records: list[dict[str, object]]) -> set[tuple[str, str]]:
        return {(str(row["measure_key"]), str(row["period"])) for row in records if row["forecast_status"] == "forecast"}

    compared = {key for key, _ in forecasts(before) & forecasts(after)}
    return [
        {"measure_key": key, "reason": "no forecast period is in both publications"}
        for key in align_definitions(before, after)[0]
        if key not in compared
    ]


def compare_key_indicators(
    before: list[dict[str, object]],
    after: list[dict[str, object]],
    limit: int | None = None,
) -> list[dict[str, object]]:
    """Compare shared forecast definitions and periods without fuzzy alignment."""

    shared_measures, not_compared = align_definitions(before, after)
    if not shared_measures:
        raise ComparisonError(
            "Refusing to align changed definition: no shared indicator is comparable. "
            + "; ".join(f"{row['measure_key']}: {row['reason']}" for row in not_compared)
        )

    def forecast_index(records: list[dict[str, object]]) -> dict[tuple[str, str], dict[str, object]]:
        output = {}
        for record in records:
            if record["forecast_status"] != "forecast" or record["measure_key"] not in shared_measures:
                continue
            key = (str(record["measure_key"]), str(record["period"]))
            if key in output:
                raise ComparisonError(f"Duplicate forecast value for {key[0]} in {key[1]}")
            output[key] = record
        return output

    left_values = forecast_index(before)
    right_values = forecast_index(after)
    shared = sorted(set(left_values) & set(right_values))
    if not shared:
        raise ComparisonError("The two publications have no exactly aligned shared forecast periods.")

    comparisons = []
    for key in shared:
        left = left_values[key]
        right = right_values[key]
        delta = round(float(right["value"]) - float(left["value"]), 12)
        renamed = left["definition"] != right["definition"]
        comparisons.append(
            {
                "measure": left["measure"],
                "definition": left["definition"],
                **({"to_definition": right["definition"]} if renamed else {}),
                "unit": left["unit"],
                "period": left["period"],
                "period_label": left["period_label"],
                "period_basis": left["period_basis"],
                "from": {field: left[field] for field in (
                    "publication_title", "publication_url", "workbook_url", "value",
                    "forecast_status", "sheet", "row", "column", "cell", "provenance",
                )},
                "to": {field: right[field] for field in (
                    "publication_title", "publication_url", "workbook_url", "value",
                    "forecast_status", "sheet", "row", "column", "cell", "provenance",
                )},
                "delta": delta,
                "delta_unit": left["unit"],
                "alignment": (
                    "known renamed definition; same unit, period basis, and shared forecast period"
                    if renamed
                    else "exact definition, unit, period basis, and shared forecast period"
                ),
                "source_url": right["workbook_url"],
                "retrieved_at": right["retrieved_at"],
            }
        )
    return comparisons[:limit]


def filter_key_indicators(
    records: list[dict[str, object]], query: str, limit: int = 100
) -> list[dict[str, object]]:
    """Filter already-structured Table 1 values without discarding their headers."""

    needle = _normalise(query)
    if not needle:
        raise InvalidInputError("Indicator query must not be empty")
    return [
        record
        for record in records
        if needle in _normalise(f"{record['measure']} {record['definition']}")
    ][:limit]


def search_appropriations(
    body: bytes,
    query: str,
    publication: dict[str, str],
    workbook_url: str,
    retrieved_at: str,
    limit: int = 100,
    *,
    vote_only: bool = False,
) -> list[dict[str, object]]:
    """Return one structured, provenance-complete record per published amount."""

    workbook = _open_workbook(body)
    if "Raw Data" not in workbook.sheetnames:
        raise ValueError("Treasury expenditure workbook is missing the Raw Data sheet")

    sheet = workbook["Raw Data"]
    rows = sheet.iter_rows(values_only=True)
    try:
        raw_headers = next(rows)
    except StopIteration as exc:
        raise ValueError("Treasury expenditure Raw Data sheet is empty") from exc
    headers = {clean(str(value or "")): index for index, value in enumerate(raw_headers)}
    required = {
        "Department", "Vote", "App ID", "Appropriation Name", "Category Name",
        "Group Type", "Appropriation or Category Type", "Restriction Type",
        "Functional Classification", "Amount $000", "Year", "Amount Type",
        "Periodicity", "Current Scope", "Portfolio Name",
    }
    missing = sorted(required - set(headers))
    if missing:
        raise ValueError(
            "Treasury expenditure Raw Data headers changed; missing: " + ", ".join(missing)
        )

    normal_query = normalise_query(query, vote_only=vote_only)

    def field(row: tuple[object, ...], name: str) -> object:
        index = headers[name]
        return row[index] if index < len(row) else None

    amount_column = headers["Amount $000"] + 1
    output: list[dict[str, object]] = []
    for row_number, row in enumerate(rows, start=2):
        vote = clean(str(field(row, "Vote") or ""))
        if vote_only:
            matched = _normalise(vote) == normal_query
        else:
            searchable = " ".join(
                clean(str(field(row, name) or ""))
                for name in (
                    "Department", "Vote", "Appropriation Name", "Category Name",
                    "Appropriation or Category Type", "Functional Classification",
                    "Current Scope", "Portfolio Name",
                )
            )
            matched = normal_query in _normalise(searchable)
        if not matched:
            continue

        year = field(row, "Year")
        amount = field(row, "Amount $000")
        if (
            not isinstance(year, int)
            or isinstance(year, bool)
            or not isinstance(amount, (int, float))
            or isinstance(amount, bool)
            or (isinstance(amount, float) and not math.isfinite(amount))
        ):
            raise ValueError(
                f"Treasury expenditure value has an invalid year or amount at Raw Data row {row_number}"
            )
        cell = _cell_coordinate(row_number, amount_column)
        output.append(
            {
                "department": field(row, "Department"),
                "vote": vote,
                "app_id": field(row, "App ID"),
                "appropriation_name": field(row, "Appropriation Name"),
                "category_name": field(row, "Category Name"),
                "group_type": field(row, "Group Type"),
                "appropriation_type": field(row, "Appropriation or Category Type"),
                "restriction_type": field(row, "Restriction Type"),
                "functional_classification": field(row, "Functional Classification"),
                "current_scope": field(row, "Current Scope"),
                "portfolio_name": field(row, "Portfolio Name"),
                "value": amount,
                "unit": "NZD thousand",
                "period": f"{year:04d}-06-30",
                "period_label": str(year),
                "period_basis": "Year ending 30 June",
                "forecast_status": clean(str(field(row, "Amount Type") or "")).casefold(),
                "amount_type": field(row, "Amount Type"),
                "periodicity": field(row, "Periodicity"),
                "publication_title": publication["title"],
                "publication_url": publication["url"],
                "workbook_url": workbook_url,
                "sheet": sheet.title,
                "row": row_number,
                "column": amount_column,
                "cell": cell,
                "source_url": workbook_url,
                "retrieved_at": retrieved_at,
                "provenance": f"{sheet.title}!{cell}",
            }
        )
        if len(output) >= limit:
            break
    return output


def search_xlsx(body: bytes, query: str, workbook_url: str, retrieved_at: str, limit: int = 100):
    workbook = _open_workbook(body)
    needle = query.casefold()
    output = []
    for sheet in workbook.worksheets:
        for number, row in enumerate(sheet.iter_rows(values_only=True), 1):
            values = [value.isoformat() if hasattr(value, "isoformat") else value for value in row]
            if needle not in " ".join("" if value is None else str(value) for value in values).casefold():
                continue
            output.append(
                {
                    "publication_url": workbook_url,
                    "sheet": sheet.title,
                    "row": number,
                    "values": values,
                    "retrieved_at": retrieved_at,
                    "provenance": f"{sheet.title}!{number}",
                }
            )
            if len(output) >= limit:
                return output
    return output
