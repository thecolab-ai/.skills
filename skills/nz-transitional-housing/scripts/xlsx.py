"""A small standard-library reader for the ministry's Excel downloads."""
from __future__ import annotations

import html
import io
import re
import urllib.parse
import xml.etree.ElementTree as ET
import zipfile
import zlib
from datetime import date, timedelta
from typing import Any, Iterator

from core import changed

MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL_ID = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
MAX_PART_BYTES = 300 * 1024 * 1024


def workbook_link(page: str, page_url: str, pattern: str) -> str:
    """The one workbook a page links whose file name matches. File names change with each edition."""
    links = {
        urllib.parse.urljoin(page_url, html.unescape(href))
        for href in re.findall(r'href="([^"]+)"', page)
        if re.search(pattern, html.unescape(href), re.I)
    }
    if len(links) != 1:
        raise changed(f"expected one data workbook linked from the page, found {len(links)}", page_url)
    return links.pop()


def column_number(letters: str) -> int:
    number = 0
    for letter in letters:
        number = number * 26 + ord(letter) - 64
    return number


def excel_date(serial: Any) -> str:
    """YYYY-MM-DD for an Excel day number."""
    day = float(serial)
    if not 20000 < day < 80000 or day != int(day):
        raise ValueError(f"not an Excel date: {serial}")
    return (date(1899, 12, 30) + timedelta(days=int(day))).isoformat()


class Workbook:
    def __init__(self, body: bytes, url: str):
        self.url = url
        try:
            self.book = zipfile.ZipFile(io.BytesIO(body))
            names = self.book.namelist()
        except (zipfile.BadZipFile, ValueError) as exc:
            raise changed("the download is not an Excel workbook", url) from exc
        if "xl/workbook.xml" not in names:
            raise changed("the download is not an Excel workbook", url)
        self._strings: list[str] | None = None

    def _open(self, name: str):
        try:
            info = self.book.getinfo(name)
        except KeyError as exc:
            raise changed(f"the workbook has no {name}", self.url) from exc
        if info.file_size > MAX_PART_BYTES:
            raise changed(f"{name} is larger than expected", self.url)
        return self.book.open(info)

    def strings(self) -> list[str]:
        if self._strings is None:
            found = []
            if "xl/sharedStrings.xml" in self.book.namelist():
                with self._open("xl/sharedStrings.xml") as handle:
                    for _event, element in ET.iterparse(handle):
                        if element.tag == MAIN + "si":
                            found.append("".join(node.text or "" for node in element.iter(MAIN + "t")))
                            element.clear()
            self._strings = found
        return self._strings

    def _part(self, sheet: str) -> str:
        with self._open("xl/_rels/workbook.xml.rels") as handle:
            targets = {rel.get("Id"): rel.get("Target") or "" for rel in ET.parse(handle).getroot()}
        with self._open("xl/workbook.xml") as handle:
            for node in ET.parse(handle).getroot().iter(MAIN + "sheet"):
                if node.get("name") == sheet:
                    target = targets.get(node.get(REL_ID), "")
                    return target.lstrip("/") if target.startswith("/") else "xl/" + target
        raise changed(f"the workbook has no sheet named '{sheet}'", self.url)

    def _rows(self, sheet: str) -> Iterator[tuple[str, dict[int, str]]]:
        """(row number, {column number: text}). Empty cells are absent, so only the cell reference places a value."""
        strings = self.strings()
        with self._open(self._part(sheet)) as handle:
            context = ET.iterparse(handle, events=("start", "end"))
            parent = None
            for event, element in context:
                if event == "start":
                    if element.tag == MAIN + "sheetData":
                        parent = element
                    continue
                if element.tag != MAIN + "row":
                    continue
                row: dict[int, str] = {}
                for cell in element:
                    kind = cell.get("t")
                    if kind == "inlineStr":
                        text = "".join(node.text or "" for node in cell.iter(MAIN + "t"))
                    else:
                        value = cell.find(MAIN + "v")
                        if value is None or value.text is None:
                            continue
                        text = strings[int(value.text)] if kind == "s" else value.text
                    letters = (cell.get("r") or "").rstrip("0123456789")
                    if not letters:
                        raise changed(f"a cell in '{sheet}' has no reference", self.url)
                    row[column_number(letters)] = text
                yield element.get("r") or "?", row
                if parent is not None:
                    parent.clear()

    def text(self, sheet: str) -> list[str]:
        """Every written line of a notes sheet."""
        try:
            return [line for _number, row in self._rows(sheet) if (line := " ".join(row[key] for key in sorted(row)).strip())]
        except (zipfile.BadZipFile, zlib.error, EOFError, ET.ParseError, IndexError, ValueError) as exc:
            raise changed(f"sheet '{sheet}' could not be read: {exc}", self.url) from exc

    def table(self, sheet: str, columns: tuple[str, ...]) -> Iterator[dict[str, str]]:
        """Rows by header name, with `_row` for the row number. A missing or repeated column stops the read."""
        try:
            rows = self._rows(sheet)
            _number, header = next(rows, ("", {}))
            place = {name.strip(): column for column, name in header.items()}
            missing = [name for name in columns if [value.strip() for value in header.values()].count(name) != 1]
            if missing:
                raise changed(f"sheet '{sheet}' has no single column for {', '.join(missing)}", self.url)
            for number, row in rows:
                if any(value.strip() for value in row.values()):
                    yield {"_row": number, **{name: row.get(place[name], "").strip() for name in columns}}
        except (zipfile.BadZipFile, zlib.error, EOFError, ET.ParseError, IndexError, ValueError) as exc:
            raise changed(f"sheet '{sheet}' could not be read: {exc}", self.url) from exc
