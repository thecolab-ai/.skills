"""Parse Stats NZ Building Consents release metadata, graph CSV and workbook tables."""

from __future__ import annotations

import csv
import io
import json
import math
import re
import xml.etree.ElementTree as ET
import zipfile
from html import unescape
from html.parser import HTMLParser
from urllib.parse import urljoin

MONTHS = {
    "january": 1,
    "february": 2,
    "march": 3,
    "april": 4,
    "may": 5,
    "june": 6,
    "july": 7,
    "august": 8,
    "september": 9,
    "october": 10,
    "november": 11,
    "december": 12,
}
RELEASE_PATH_RE = re.compile(
    r"/information-releases/building-consents-issued-("
    + "|".join(MONTHS)
    + r")-(20\d{2})/?",
    re.I,
)
XLSX_MAIN_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
XLSX_NS = {"a": XLSX_MAIN_NS}
XLSX_REL_ATTR = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"


SERIES = {
    "1110A1A": ("Houses", "count", "number"),
    "1121A1A": ("Apartments", "count", "number"),
    "1122A1A": ("Retirement village units", "count", "number"),
    "1129A1A": ("Townhouses, flats, and units", "count", "number"),
    "1100A1A": ("All new dwellings", "count", "number"),
    "1100A3A": ("All new dwellings", "floor_area", "thousand square metres"),
    "1100A2A": ("All new dwellings", "value", "NZD million"),
    "1000B2A": ("Residential alterations and additions", "value", "NZD million"),
    "1000C2A": ("All residential buildings", "value", "NZD million"),
    "2110C2A": ("Hostels, boarding houses, and prisons", "value", "NZD million"),
    "2120C2A": ("Hotels, motels, and short-term accommodation", "value", "NZD million"),
    "2200C2A": ("Hospitals, nursing homes, and health buildings", "value", "NZD million"),
    "2300C2A": ("Education buildings", "value", "NZD million"),
    "2400C2A": ("Social, cultural, and religious buildings", "value", "NZD million"),
    "2510C2A": ("Shops, restaurants, and bars", "value", "NZD million"),
    "2520C2A": ("Offices, administration, and public transport", "value", "NZD million"),
    "2610C2A": ("Storage buildings", "value", "NZD million"),
    "2620C2A": ("Factories and industrial buildings", "value", "NZD million"),
    "2700C2A": ("Farm buildings", "value", "NZD million"),
    "2000A3A": ("All non-residential buildings", "floor_area", "thousand square metres"),
    "2000C2A": ("All non-residential buildings", "value", "NZD million"),
    "0002C2A": ("All buildings", "value", "NZD million"),
    "3000C2A": ("Non-building construction", "value", "NZD million"),
    "0001C2A": ("All construction", "value", "NZD million"),
}


class _ReleaseParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.payload: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag == "div" and values.get("id") == "pageViewData":
            self.payload = values.get("data-value")


def _walk(value):
    yield value
    if isinstance(value, dict):
        for child in value.values():
            yield from _walk(child)
    elif isinstance(value, list):
        for child in value:
            yield from _walk(child)


def _number(value: str):
    try:
        parsed = float(value.replace(",", ""))
    except ValueError:
        return value
    if not math.isfinite(parsed):
        return value
    return int(parsed) if parsed.is_integer() else parsed


def discover_latest_release_url(html: str, source_url: str) -> str:
    """Return the newest monthly building-consents release URL from Stats NZ's topic page."""
    parser = _ReleaseParser()
    parser.feed(html)
    candidates: list[tuple[int, int, str]] = []
    if parser.payload:
        try:
            view = json.loads(parser.payload)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Stats NZ topic metadata is invalid JSON: {exc}") from exc
        for node in _walk(view):
            if not isinstance(node, str):
                continue
            match = RELEASE_PATH_RE.search(node)
            if match:
                month = MONTHS[match.group(1).lower()]
                year = int(match.group(2))
                path = match.group(0).rstrip("/") + "/"
                candidates.append((year, month, urljoin(source_url, path)))
    if not candidates:
        for match in RELEASE_PATH_RE.finditer(html):
            month = MONTHS[match.group(1).lower()]
            year = int(match.group(2))
            path = match.group(0).rstrip("/") + "/"
            candidates.append((year, month, urljoin(source_url, path)))
    if not candidates:
        raise ValueError("Stats NZ building topic page exposed no monthly building-consents release URL")
    candidates.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return candidates[0][2]


def parse_release(html: str, source_url: str, retrieved_at: str) -> dict:
    parser = _ReleaseParser()
    parser.feed(html)
    if not parser.payload:
        raise ValueError("Stats NZ release page no longer exposes pageViewData")
    try:
        view = json.loads(parser.payload)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Stats NZ release metadata is invalid JSON: {exc}") from exc
    if not isinstance(view, dict):
        raise ValueError("Stats NZ release metadata root must be an object")

    release = view.get("DateTaxonomyTerm") or {}
    if not isinstance(release, dict):
        raise ValueError("Stats NZ release date metadata must be an object")
    documents = []
    graphs_by_heading: dict[str, list[dict]] = {}
    seen_records: dict[str, set[tuple]] = {}
    for node in _walk(view):
        if not isinstance(node, dict):
            continue
        if node.get("DocumentLink"):
            documents.append(
                {
                    "title": node.get("Title") or node.get("Name"),
                    "format": node.get("DocumentFileType"),
                    "size": node.get("DocumentSize"),
                    "url": urljoin(source_url, node["DocumentLink"]),
                    "source_url": source_url,
                    "retrieved_at": retrieved_at,
                }
            )
        if not isinstance(node.get("SeriesData"), list):
            continue
        heading = node.get("GraphHeading") or node.get("Title") or "Stats NZ series"
        for series in node["SeriesData"]:
            if not isinstance(series, dict):
                raise ValueError("Stats NZ graph series entries must be objects")
            raw = unescape(series.get("GraphCsvData") or "")
            rows = [row for row in csv.reader(io.StringIO(raw)) if row]
            if not rows:
                continue
            records = []
            if len(rows[0]) == 2 and re.fullmatch(r"\d{4}-\d{2}-\d{2}", rows[0][0]):
                for row in rows:
                    if len(row) < 2:
                        continue
                    period, value = row[0], row[1]
                    records.append(
                        {
                            "period": period,
                            "value": _number(value),
                            "series": series.get("Title"),
                            "measure": "new_dwellings",
                            "unit": "number",
                            "source_url": source_url,
                            "retrieved_at": retrieved_at,
                            "provenance": heading,
                        }
                    )
            elif len(rows) > 1:
                dimension = rows[0][0]
                categories = rows[0][1:]
                for row in rows[1:]:
                    for category, value in zip(categories, row[1:]):
                        records.append(
                            {
                                "period": row[0],
                                "dimension": dimension,
                                "category": category,
                                "value": _number(value),
                                "series": series.get("Title"),
                                "unit": "$" if "Value" in heading else "number",
                                "source_url": source_url,
                                "retrieved_at": retrieved_at,
                                "provenance": heading,
                            }
                        )
            if records:
                bucket = graphs_by_heading.setdefault(heading, [])
                seen = seen_records.setdefault(heading, set())
                for record in records:
                    key = (
                        record.get("period"),
                        record.get("series"),
                        record.get("dimension"),
                        record.get("category"),
                    )
                    if key not in seen:
                        seen.add(key)
                        bucket.append(record)

    graphs = [{"heading": heading, "records": records} for heading, records in graphs_by_heading.items()]
    documents = list({item["url"]: item for item in documents}.values())
    if not documents or not graphs:
        raise ValueError("Stats NZ release schema changed: documents or graph series are missing")
    return {
        "title": view.get("Title"),
        "publication_date": release.get("PublicationDate"),
        "display_date": release.get("DateString"),
        "documents": documents,
        "graphs": graphs,
        "source_url": source_url,
        "retrieved_at": retrieved_at,
    }


def graph_records(release: dict, phrase: str) -> list[dict]:
    needle = phrase.casefold()
    for graph in release["graphs"]:
        if needle in graph["heading"].casefold():
            return graph["records"]
    raise ValueError(f"Stats NZ release no longer exposes the expected graph: {phrase}")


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


def _cell_value(cell: ET.Element, shared: list[str]):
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
            raise ValueError(f"Stats NZ workbook shared string index out of range: {index}")
        return shared[index]
    if cell_type in {"str", "e"}:
        return raw
    if cell_type == "b":
        return raw == "1"
    try:
        parsed = float(raw)
        return int(parsed) if parsed.is_integer() and "." not in raw and "e" not in raw.lower() else parsed
    except ValueError:
        return raw


def _read_table1_sheets(body: bytes) -> list[tuple[str, list[list[object]]]]:
    try:
        with zipfile.ZipFile(io.BytesIO(body)) as zf:
            names = set(zf.namelist())
            shared: list[str] = []
            if "xl/sharedStrings.xml" in names:
                shared_root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
                for si in shared_root.findall("a:si", XLSX_NS):
                    shared.append("".join(t.text or "" for t in si.iter(f"{{{XLSX_MAIN_NS}}}t")))
            workbook = ET.fromstring(zf.read("xl/workbook.xml"))
            rels = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
            relmap = {rel.attrib["Id"]: rel.attrib["Target"] for rel in rels if "Id" in rel.attrib and "Target" in rel.attrib}
            output: list[tuple[str, list[list[object]]]] = []
            for sheet in workbook.findall("a:sheets/a:sheet", XLSX_NS):
                title = sheet.attrib.get("name", "")
                if not title.startswith("Table 1"):
                    continue
                target = relmap.get(sheet.attrib.get(XLSX_REL_ATTR, ""), "")
                if not target:
                    continue
                path = target.lstrip("/") if target.startswith("/") else (target if target.startswith("xl/") else "xl/" + target.lstrip("/"))
                rows: list[list[object]] = []
                max_row_seen = 0
                with zf.open(path) as handle:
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
                            row_vals.append(_cell_value(cell, shared))
                            col_cursor = col_idx + 1
                        rows.append(row_vals)
                        max_row_seen = row_num
                        elem.clear()
                output.append((title, rows))
            return output
    except (zipfile.BadZipFile, KeyError, ET.ParseError, ValueError) as exc:
        raise ValueError(f"Stats NZ workbook could not be opened: {exc}") from exc


def parse_annual_workbook(body: bytes, workbook_url: str, retrieved_at: str) -> list[dict]:
    sheets = _read_table1_sheets(body)
    records = []
    for title, rows in sheets:
        code_row = next(
            (index for index, row in enumerate(rows) if any(str(value or "") in SERIES for value in row)),
            None,
        )
        if code_row is None:
            continue
        codes = {column: str(value) for column, value in enumerate(rows[code_row]) if str(value or "") in SERIES}
        annual_start = next(
            (index for index in range(code_row + 1, len(rows)) if rows[index] and str(rows[index][0] or "").startswith("Year ended")),
            None,
        )
        if annual_start is None:
            continue
        for row_number in range(annual_start + 1, len(rows)):
            row = rows[row_number]
            if not row:
                continue
            if str(row[0] or "").strip() == "Month":
                break
            if not re.fullmatch(r"\d{4}", str(row[0] or "").strip()):
                continue
            period = str(row[0]).strip()
            for column, code in codes.items():
                if column >= len(row):
                    continue
                val = row[column]
                if isinstance(val, bool) or not isinstance(val, (int, float)):
                    continue
                coord = f"{_index_to_col(column)}{row_number + 1}"
                if isinstance(val, float) and not math.isfinite(val):
                    raise ValueError(
                        f"Stats NZ workbook contains non-finite numeric value at {title}!{coord}"
                    )
                building_type, measure, unit = SERIES[code]
                records.append(
                    {
                        "period": period,
                        "period_context": "year ended release month",
                        "region": "New Zealand",
                        "building_type": building_type,
                        "measure": measure,
                        "value": val,
                        "unit": unit,
                        "series_reference": f"BLDM.SFTZ.{code}",
                        "workbook_url": workbook_url,
                        "source_url": workbook_url,
                        "retrieved_at": retrieved_at,
                        "provenance": f"{title}!{coord}",
                        "revision_status": "latest release workbook; subject to revision",
                    }
                )
    if not records:
        raise ValueError("Stats NZ workbook schema changed: no annual Table 1 series were found")
    return records
