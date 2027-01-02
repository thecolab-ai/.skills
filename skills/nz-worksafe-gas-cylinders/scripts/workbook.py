#!/usr/bin/env python3
"""Small bounded .xlsx reader (stdlib only): cell text, dates by cell style, merged cells."""
from __future__ import annotations

import io
import re
import zipfile
import zlib
from dataclasses import dataclass, field
from datetime import date, timedelta
from xml.etree import ElementTree

MAX_BYTES = 64 * 1024 * 1024
MAX_ROWS = 50_000
MAX_COLUMNS = 40  # One register's sheet is formatted out to column XFA. Nothing past the table is read.
OFFICE = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


@dataclass
class Sheet:
    rows: dict[int, dict[int, str | date]] = field(default_factory=dict)
    headings: set[int] = field(default_factory=set)  # rows whose first cell is merged across the table


def local(element: ElementTree.Element) -> str:
    return element.tag.rsplit("}", 1)[-1]


def run_text(element: ElementTree.Element) -> str:
    """Text runs joined, without phonetic guides."""
    return "".join((child.text or "") if local(child) == "t" else run_text(child) if local(child) == "r" else ""
                   for child in element)


def position(reference: str) -> tuple[int, int]:
    found = re.fullmatch(r"\$?([A-Z]{1,3})\$?([1-9]\d{0,6})", reference)
    if not found:
        raise ValueError(f"unreadable cell reference {reference[:20]!r}")
    column = 0
    for letter in found[1]:
        column = column * 26 + ord(letter) - 64
    return int(found[2]), column


def clean(value: str) -> str:
    """Each line trimmed, and blank lines dropped."""
    lines = (" ".join(line.replace("\u200b", "").split()) for line in value.replace("_x000D_", "").splitlines())
    return "\n".join(line for line in lines if line)


class Workbook:
    def __init__(self, blob: bytes) -> None:
        try:
            self.archive = zipfile.ZipFile(io.BytesIO(blob))
            if sum(member.file_size for member in self.archive.infolist()) > MAX_BYTES:
                raise ValueError("the workbook expands past the size limit")
            links = {link.get("Id"): link.get("Target", "") for link in self.part("xl/_rels/workbook.xml.rels")}
            book = self.part("xl/workbook.xml")
            if any(local(e) == "workbookPr" and e.get("date1904") in ("1", "true") for e in book):
                raise ValueError("the workbook counts dates from 1904")
            self.sheets = {}
            for element in book.iter():
                if local(element) == "sheet":
                    target = links[element.get(OFFICE + "id")]
                    self.sheets[element.get("name")] = target.lstrip("/") if target.startswith("/") else "xl/" + target
            names = self.archive.namelist()
            self.strings = [run_text(item) for item in self.part("xl/sharedStrings.xml")] if "xl/sharedStrings.xml" in names else []
            self.date_styles = self._date_styles() if "xl/styles.xml" in names else set()
            self.modified = None
            if "docProps/core.xml" in names:
                stamps = [e.text or "" for e in self.part("docProps/core.xml") if local(e) == "modified"]
                self.modified = stamps[0][:10] if stamps and re.match(r"\d{4}-\d\d-\d\d", stamps[0]) else None
        except (zipfile.BadZipFile, zlib.error, KeyError, EOFError, RuntimeError, NotImplementedError, ElementTree.ParseError) as exc:
            raise ValueError(f"the download is not a readable workbook ({type(exc).__name__})") from exc

    def part(self, name: str) -> ElementTree.Element:
        body = self.archive.read(name)
        if b"<!DOCTYPE" in body or b"<!ENTITY" in body:
            raise ValueError("the workbook holds a document type declaration")
        return ElementTree.fromstring(body)

    def _date_styles(self) -> set[int]:
        dates, own = set(), {}
        root = self.part("xl/styles.xml")
        for element in root.iter():
            if local(element) == "numFmt":
                code = re.sub(r'"[^"]*"|\\.|\[[^\]]*\]', "", element.get("formatCode", "")).lower()
                own[int(element.get("numFmtId"))] = "y" in code or "d" in code
        for group in root:
            if local(group) == "cellXfs":
                for index, style in enumerate(group):
                    number = int(style.get("numFmtId", "0"))
                    if own.get(number, 14 <= number <= 17 or number == 22):
                        dates.add(index)
        return dates

    def _value(self, cell: ElementTree.Element) -> str | date | None:
        kind = cell.get("t", "n")
        held = {local(child): child for child in cell}
        if kind == "inlineStr" and "is" in held:
            return clean(run_text(held["is"])) or None
        raw = held["v"].text if "v" in held else None
        if raw is None or kind == "e":
            return None
        if kind == "s":
            return clean(self.strings[int(raw)]) or None
        if kind != "n":
            return clean(raw) or None
        number = float(raw)
        if int(cell.get("s", "0")) in self.date_styles and 1 <= number < 2_958_466:
            return date(1899, 12, 30) + timedelta(days=int(number))
        return format(number, ".15g")

    def read(self, name: str) -> Sheet:
        """Rows by row number, then column number. Every cell of a merged block gets the block's value, unless it is a heading."""
        if name not in self.sheets:
            raise ValueError(f"the workbook has no sheet named {name!r}")
        sheet = Sheet()
        try:
            root = self.part(self.sheets[name])
        except (KeyError, zipfile.BadZipFile, zlib.error, EOFError, ElementTree.ParseError) as exc:
            raise ValueError(f"sheet {name!r} is damaged ({type(exc).__name__})") from exc
        for row in (e for e in root.iter() if local(e) == "row"):
            if len(sheet.rows) >= MAX_ROWS:
                raise ValueError(f"sheet {name!r} runs past {MAX_ROWS} rows")
            for cell in row:
                line, column = position(cell.get("r", ""))
                if column <= MAX_COLUMNS and (value := self._value(cell)) is not None:
                    sheet.rows.setdefault(line, {})[column] = value
        for merge in (e for e in root.iter() if local(e) == "mergeCell"):
            first, last = map(position, merge.get("ref", "").split(":"))
            if first[1] == 1 and last[1] > 2:
                sheet.headings.add(first[0])
            elif first[1] == last[1] and first[1] <= MAX_COLUMNS and first[0] in sheet.rows and first[1] in sheet.rows[first[0]]:
                for line in range(first[0] + 1, min(last[0], first[0] + 200) + 1):
                    sheet.rows.setdefault(line, {})[first[1]] = sheet.rows[first[0]][first[1]]
        return sheet
