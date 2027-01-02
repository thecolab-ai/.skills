#!/usr/bin/env python3
"""Read the Commerce Commission airport disclosure workbook with the standard library."""
from __future__ import annotations

import io
import re
import zipfile
import zlib
import xml.etree.ElementTree as ET
from datetime import date, timedelta
from typing import Any, Iterator

from frame import Fail

NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
COLUMNS = ("Airport", "Disclosure year", "Actual or forecast", "Schedule reference", "Schedule", "Section",
           "Category", "Sub-category", "Description", "Period beginning", "Period ending", "Units", "Value")
MAX_SHEET = 200_000_000


def excel_date(serial: str | None) -> str | None:
    """Excel day number to an ISO date."""
    if not serial or not re.fullmatch(r"\d{4,6}(?:\.0+)?", serial):
        return None
    return (date(1899, 12, 30) + timedelta(days=int(float(serial)))).isoformat()


class Workbook:
    def __init__(self, data: bytes):
        try:
            self.zip = zipfile.ZipFile(io.BytesIO(data))
            if any(item.file_size > MAX_SHEET for item in self.zip.infolist()):
                raise Fail(6, "the workbook is far larger than expected")
            book = ET.fromstring(self.zip.read("xl/workbook.xml"))
            targets = {r.get("Id"): r.get("Target") for r in ET.fromstring(self.zip.read("xl/_rels/workbook.xml.rels"))}
            self.sheets = {}
            for sheet in book.iter(NS + "sheet"):
                target = targets[sheet.get(REL)].lstrip("/")
                self.sheets[sheet.get("name")] = target if target.startswith("xl/") else "xl/" + target
            self.strings = ["".join(t.text or "" for t in item.iter(NS + "t"))
                            for item in ET.fromstring(self.zip.read("xl/sharedStrings.xml")).findall(NS + "si")]
        except (zipfile.BadZipFile, KeyError, ET.ParseError, zlib.error) as exc:
            raise Fail(6, f"the airport workbook cannot be read: {exc}") from exc

    def rows(self, name: str) -> Iterator[dict[str, str]]:
        """Rows as column letter to text. Blank cells are left out."""
        if name not in self.sheets:
            raise Fail(6, f"the airport workbook has no {name} sheet any more")
        try:
            with self.zip.open(self.sheets[name]) as handle:
                for _, element in ET.iterparse(handle):
                    if element.tag != NS + "row":
                        continue
                    row = {}
                    for cell in element.findall(NS + "c"):
                        text = self._text(cell)
                        if text is not None and text.strip():
                            row[re.match("[A-Z]+", cell.get("r", ""))[0]] = text.strip()
                    element.clear()
                    if row:
                        yield row
        except (ET.ParseError, zlib.error, zipfile.BadZipFile, TypeError, IndexError, ValueError) as exc:
            raise Fail(6, f"the {name} sheet cannot be read: {exc}") from exc

    def _text(self, cell: ET.Element) -> str | None:
        if cell.get("t") == "inlineStr":
            return "".join(t.text or "" for t in cell.iter(NS + "t"))
        value = cell.find(NS + "v")
        if value is None or value.text is None:
            return None
        return self.strings[int(value.text)] if cell.get("t") == "s" else value.text

    def database(self) -> Iterator[dict[str, Any]]:
        """The Database sheet as records keyed by its own column names."""
        letters = None
        for row in self.rows("Database"):
            if letters is None:
                letters = {text: letter for letter, text in row.items()}
                missing = [name for name in COLUMNS if name not in letters]
                if missing:
                    raise Fail(6, f"the Database sheet has lost columns: {', '.join(missing)}")
                continue
            yield {name: row.get(letters[name]) for name in COLUMNS}

    def release(self) -> dict[str, str | None]:
        """The newest entry of the Versions sheet."""
        entries = [r for r in self.rows("Versions") if excel_date(r.get("C"))]
        if not entries:
            return {"database": None, "version": None, "released": None}
        last = max(entries, key=lambda r: int(float(r["C"])))
        version = last.get("B")
        return {"database": last.get("A"), "version": f"{float(version):g}" if version and re.fullmatch(r"[\d.]+", version) else version,
                "released": excel_date(last["C"])}
