#!/usr/bin/env python3
"""Read one sheet of an .xlsx with the standard library."""
from __future__ import annotations

import io
import re
import xml.etree.ElementTree as ET
import zipfile
import zlib
from datetime import date, timedelta

from support import SkillError, number

NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
MAX_UNPACKED = 200 * 1024 * 1024


def excel_date(raw: str, what: str) -> str:
    serial = number(raw, what)
    if not 30000 < serial < 70000 or serial != int(serial):
        raise SkillError(6, f"schema failure: {what} is not a whole-day Excel date: {raw!r}")
    return (date(1899, 12, 30) + timedelta(days=int(serial))).isoformat()


def read_sheet(body: bytes, sheet: str, columns: tuple[str, ...]) -> tuple[list[str], list[dict[str, str]]]:
    """(header, rows). Blank cells are missing from the file, so cells are placed by reference, not order."""
    try:
        with zipfile.ZipFile(io.BytesIO(body)) as book:
            if sum(item.file_size for item in book.infolist()) > MAX_UNPACKED:
                raise SkillError(6, "schema failure: workbook is far larger than expected")
            strings: list[str] = []
            if "xl/sharedStrings.xml" in book.namelist():
                strings = ["".join(t.text or "" for t in item.iter(f"{NS}t")) for item in ET.fromstring(book.read("xl/sharedStrings.xml"))]
            targets = {rel.get("Id"): rel.get("Target", "") for rel in ET.fromstring(book.read("xl/_rels/workbook.xml.rels"))}
            sheets = {item.get("name"): targets[item.get(REL)] for item in ET.fromstring(book.read("xl/workbook.xml")).iter(f"{NS}sheet")}
            if sheet not in sheets:
                raise SkillError(6, f"schema failure: workbook has no {sheet!r} sheet")
            path = sheets[sheet].lstrip("/")
            root = ET.fromstring(book.read(path if path.startswith("xl/") else f"xl/{path}"))
            table: list[dict[str, str]] = []
            for row in root.iter(f"{NS}row"):
                cells: dict[str, str] = {}
                for cell in row.iter(f"{NS}c"):
                    text = cell.findtext(f"{NS}v")
                    if text is None:
                        text = "".join(t.text or "" for t in cell.iter(f"{NS}t"))
                    elif cell.get("t") == "s":
                        text = strings[int(text)]
                    if text.strip():
                        cells[re.match(r"[A-Z]+", cell.get("r", "")).group(0)] = text.strip()  # type: ignore[union-attr]
                if cells:
                    table.append(cells)
    except (zipfile.BadZipFile, zlib.error, ET.ParseError, KeyError, IndexError, ValueError, AttributeError) as exc:
        raise SkillError(6, f"schema failure: unreadable workbook: {exc}") from exc
    if len(table) < 2:
        raise SkillError(6, f"schema failure: sheet {sheet!r} has no rows")
    header = table[0]
    missing = [name for name in columns if name not in header.values()]
    if missing:
        raise SkillError(6, f"schema failure: sheet {sheet!r} no longer has column(s): {', '.join(missing)}")
    return list(header.values()), [{name: cells.get(ref, "") for ref, name in header.items()} for cells in table[1:]]
