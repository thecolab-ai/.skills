#!/usr/bin/env python3
"""Small bounded .xlsx reader (stdlib only): sheet names and cell values."""
from __future__ import annotations

import io
import re
import zipfile
import zlib
from collections.abc import Iterator
from datetime import date, timedelta
from xml.etree import ElementTree

MAX_MEMBERS = 200
MAX_MEMBER_BYTES = 256 * 1024 * 1024
MAX_TOTAL_BYTES = 512 * 1024 * 1024
MAX_ROWS = 1_000_000
RELATIONSHIP_ID = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
CELL_REF = re.compile(r"^([A-Z]{1,3})([1-9][0-9]*)$")

Row = tuple[int, dict[int, object]]


class WorkbookError(Exception):
    """The file is not a readable workbook, or breaks a safety bound."""


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _column(letters: str) -> int:
    number = 0
    for letter in letters:
        number = number * 26 + ord(letter) - 64
    return number


def _text(element: ElementTree.Element) -> str:
    """Join text runs, skipping phonetic guides."""
    parts: list[str] = []
    for child in element:
        kind = _local(child.tag)
        if kind == "t":
            parts.append(child.text or "")
        elif kind == "r":
            parts.append(_text(child))
    return "".join(parts)


def _number(raw: str) -> int | float:
    value = float(raw)
    if value != value or value in (float("inf"), float("-inf")):
        raise WorkbookError("workbook has a non-finite number")
    return int(value) if value.is_integer() else value


def excel_date(serial: object) -> date | None:
    """Convert a 1900-system Excel serial; None when it is not a plausible date."""
    if isinstance(serial, bool) or not isinstance(serial, (int, float)) or not 20000 <= serial <= 80000:
        return None
    return date(1899, 12, 30) + timedelta(days=int(serial))


class Workbook:
    def __init__(self, blob: bytes) -> None:
        if not blob.startswith(b"PK"):
            raise WorkbookError("download is not an .xlsx workbook")
        try:
            self._archive = zipfile.ZipFile(io.BytesIO(blob))
            members = self._archive.infolist()
            if len(members) > MAX_MEMBERS:
                raise WorkbookError("workbook has too many parts")
            if any(m.file_size > MAX_MEMBER_BYTES for m in members) or sum(m.file_size for m in members) > MAX_TOTAL_BYTES:
                raise WorkbookError("workbook expands beyond the size limit")
            names = {m.filename for m in members}
            targets: dict[str, str] = {}
            for rel in self._parse("xl/_rels/workbook.xml.rels"):
                target = rel.attrib.get("Target", "")
                targets[rel.attrib.get("Id", "")] = target.lstrip("/") if target.startswith("/") else f"xl/{target}"
            root = self._parse("xl/workbook.xml")
            for element in root:
                if _local(element.tag) == "workbookPr" and element.attrib.get("date1904") in ("1", "true"):
                    raise WorkbookError("workbook uses the unsupported 1904 date system")
            self._sheets: dict[str, str] = {}
            for element in root.iter():
                if _local(element.tag) == "sheet":
                    path = targets.get(element.attrib.get(RELATIONSHIP_ID, ""), "")
                    if path in names and path.startswith("xl/worksheets/"):
                        self._sheets[element.attrib.get("name", "")] = path
            self._strings: list[str] = []
            if "xl/sharedStrings.xml" in names:
                self._strings = [_text(item) for item in self._parse("xl/sharedStrings.xml")]
        except (zipfile.BadZipFile, KeyError, ElementTree.ParseError, zlib.error, EOFError, RuntimeError, NotImplementedError) as exc:
            raise WorkbookError(f"workbook could not be read ({type(exc).__name__})") from exc
        if not self._sheets:
            raise WorkbookError("workbook has no worksheets")

    def _parse(self, name: str) -> ElementTree.Element:
        return ElementTree.fromstring(self._archive.read(name))

    @property
    def sheets(self) -> list[str]:
        return list(self._sheets)

    def rows(self, sheet: str) -> Iterator[Row]:
        """Yield (row number, {column number: value}) for rows that hold a value."""
        if sheet not in self._sheets:
            raise WorkbookError(f"worksheet {sheet!r} is missing")
        try:
            with self._archive.open(self._sheets[sheet]) as handle:
                data: ElementTree.Element | None = None
                count = 0
                for event, element in ElementTree.iterparse(handle, events=("start", "end")):
                    kind = _local(element.tag)
                    if event == "start":
                        if kind == "sheetData":
                            data = element
                        continue
                    if kind != "row":
                        continue
                    count += 1
                    if count > MAX_ROWS:
                        raise WorkbookError("worksheet exceeds the row limit")
                    cells = self._cells(element)
                    if cells:
                        yield int(element.attrib["r"]), cells
                    if data is not None:
                        data.clear()
        except (zipfile.BadZipFile, ElementTree.ParseError, zlib.error, EOFError, KeyError, ValueError, IndexError) as exc:
            raise WorkbookError(f"worksheet {sheet!r} could not be read ({type(exc).__name__})") from exc

    def _cells(self, row: ElementTree.Element) -> dict[int, object]:
        cells: dict[int, object] = {}
        for cell in row:
            match = CELL_REF.match(cell.attrib.get("r", ""))
            if not match:
                raise WorkbookError("worksheet cell has no reference")
            kind = cell.attrib.get("t", "n")
            value: object = None
            for child in cell:
                tag = _local(child.tag)
                if tag == "is":
                    value = _text(child)
                elif tag == "v" and child.text is not None:
                    if kind == "s":
                        value = self._strings[int(child.text)]
                    elif kind == "n":
                        value = _number(child.text)
                    else:
                        value = child.text
            if isinstance(value, str):
                value = " ".join(value.split())
            if value not in (None, ""):
                cells[_column(match.group(1))] = value
        return cells
