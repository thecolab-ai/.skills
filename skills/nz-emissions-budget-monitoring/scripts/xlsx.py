"""Small read-only XLSX reader (standard library). Reads stored values only and never recalculates a formula."""
from __future__ import annotations

import io
import posixpath
import re
import zipfile
import zlib
from datetime import date, datetime, timedelta
from xml.etree import ElementTree as ET

from common import SourceError

MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL_ID = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
MAX_PART = 120_000_000


class WorkbookError(SourceError):
    """The file is not a workbook this reader can trust."""


class CellError(str):
    """A spreadsheet error stored in a cell, such as #N/A or #REF!."""


def column_number(letters: str) -> int:
    number = 0
    for letter in letters:
        number = number * 26 + ord(letter) - 64
    return number


def as_date(value) -> date | None:
    """The day for an Excel serial number (1900 system), or None if the value cannot be one."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 20_000 <= value <= 80_000:
        return None
    return (datetime(1899, 12, 30) + timedelta(days=int(value))).date()


class Workbook:
    def __init__(self, blob: bytes) -> None:
        try:
            self.archive = zipfile.ZipFile(io.BytesIO(blob))
            book = ET.fromstring(self._part("xl/workbook.xml"))
            links = ET.fromstring(self._part("xl/_rels/workbook.xml.rels"))
        except (zipfile.BadZipFile, ET.ParseError, KeyError, zlib.error, EOFError) as exc:
            raise WorkbookError(f"the download is not a readable workbook: {exc}") from exc
        properties = book.find(MAIN + "workbookPr")
        if properties is not None and properties.get("date1904") in {"1", "true"}:
            raise WorkbookError("the workbook uses the 1904 date system, which this reader does not support")
        targets = {link.get("Id"): link.get("Target", "") for link in links}
        self.parts: dict[str, str] = {}
        for sheet in book.iter(MAIN + "sheet"):
            target = targets.get(sheet.get(REL_ID), "")
            path = target.lstrip("/") if target.startswith("/") else posixpath.normpath("xl/" + target)
            self.parts[sheet.get("name", "")] = path
        self._strings: list[str] | None = None

    @property
    def names(self) -> list[str]:
        return list(self.parts)

    def _part(self, path: str) -> bytes:
        if self.archive.getinfo(path).file_size > MAX_PART:
            raise WorkbookError(f"{path} is too large to read")
        return self.archive.read(path)

    def _text(self, index: str) -> str:
        if self._strings is None:
            self._strings = []
            if "xl/sharedStrings.xml" in self.archive.namelist():
                for _, item in ET.iterparse(io.BytesIO(self._part("xl/sharedStrings.xml"))):
                    if item.tag == MAIN + "si":
                        # Phonetic guides (rPh) are not part of the cell's text.
                        runs = [item.find(MAIN + "t"), *(run.find(MAIN + "t") for run in item.findall(MAIN + "r"))]
                        self._strings.append("".join(run.text or "" for run in runs if run is not None))
                        item.clear()
        return self._strings[int(index)]

    def rows(self, name: str, last_row: int | None = None) -> dict[int, dict[str, object]]:
        """Row number to {column letters: value}. Blank cells are left out, and error cells are CellError."""
        if name not in self.parts:
            raise WorkbookError(f"the workbook has no sheet named {name!r}")
        found: dict[int, dict[str, object]] = {}
        try:
            for _, row in ET.iterparse(io.BytesIO(self._part(self.parts[name]))):
                if row.tag != MAIN + "row":
                    continue
                cells: dict[str, object] = {}
                for cell in row.findall(MAIN + "c"):
                    value = self._value(cell)
                    if value is not None and value != "":
                        cells[re.sub(r"\d", "", cell.get("r", ""))] = value
                number = int(row.get("r", "0"))
                row.clear()
                if last_row is not None and number > last_row:
                    break
                if cells:
                    found[number] = cells
        except (KeyError, IndexError, ValueError, ET.ParseError, zipfile.BadZipFile, zlib.error, EOFError) as exc:
            raise WorkbookError(f"sheet {name!r} cannot be read: {exc}") from exc
        return found

    def _value(self, cell) -> object:
        kind = cell.get("t", "n")
        if kind == "inlineStr":
            return "".join(text.text or "" for text in cell.iter(MAIN + "t"))
        raw = cell.findtext(MAIN + "v")
        if raw is None:
            return None
        if kind == "s":
            return self._text(raw)
        if kind == "e":
            return CellError(raw)
        if kind == "b":
            return raw == "1"
        if kind == "str":
            return raw
        if kind == "d":
            return raw
        return float(raw)
