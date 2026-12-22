#!/usr/bin/env python3
"""Read one sheet of an XLSX workbook with the standard library."""
from __future__ import annotations

import io
import posixpath
import re
import xml.etree.ElementTree as ET
import zipfile
import zlib

MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
MAX_PART = 400_000_000


class WorkbookError(ValueError):
    pass


def _column(reference: str) -> int:
    number = 0
    for letter in re.match(r"[A-Z]+", reference)[0]:
        number = number * 26 + ord(letter) - 64
    return number


def read_sheet(body: bytes, name: str) -> dict:
    """Return {row: {column: text or float}}, both counted from 1. Blank cells are absent."""
    try:
        with zipfile.ZipFile(io.BytesIO(body)) as archive:
            if any(item.file_size > MAX_PART for item in archive.infolist()):
                raise WorkbookError("a workbook part is too large")
            if b"<!ENTITY" in archive.read("xl/workbook.xml"):
                raise WorkbookError("the workbook declares XML entities")
            sheets = {s.get("name"): s.get(REL) for s in ET.fromstring(archive.read("xl/workbook.xml")).iter(f"{MAIN}sheet")}
            if name not in sheets:
                raise WorkbookError(f"the workbook has no sheet named {name!r}")
            targets = {r.get("Id"): r.get("Target") for r in ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))}
            target = targets[sheets[name]]
            path = target.lstrip("/") if target.startswith("/") else posixpath.normpath(posixpath.join("xl", target))
            shared: list = []
            if "xl/sharedStrings.xml" in archive.namelist():
                for item in ET.fromstring(archive.read("xl/sharedStrings.xml")).findall(f"{MAIN}si"):
                    # Skip phonetic runs, which are not part of the displayed text.
                    parts = [t for t in item.findall(f"{MAIN}t")] + [t for r in item.findall(f"{MAIN}r") for t in r.findall(f"{MAIN}t")]
                    shared.append("".join(t.text or "" for t in parts))
            rows: dict = {}
            with archive.open(path) as handle:
                for _, row in ET.iterparse(handle):
                    if row.tag != f"{MAIN}row":
                        continue
                    cells = {}
                    for cell in row.findall(f"{MAIN}c"):
                        value, kind = cell.find(f"{MAIN}v"), cell.get("t")
                        if kind == "inlineStr":
                            text: object = "".join(t.text or "" for t in cell.iter(f"{MAIN}t"))
                        elif value is None or value.text is None:
                            continue
                        elif kind == "s":
                            text = shared[int(value.text)]
                        elif kind == "e":
                            raise WorkbookError(f"cell {cell.get('r')} holds an error value")
                        else:
                            text = value.text if kind in ("str", "b") else float(value.text)
                        if isinstance(text, str):
                            text = " ".join(text.split())
                        if text != "":
                            cells[_column(cell.get("r"))] = text
                    if cells:
                        rows[int(row.get("r"))] = cells
                    row.clear()
            return rows
    except (zipfile.BadZipFile, zlib.error, EOFError, KeyError, IndexError, ValueError, TypeError, ET.ParseError, RuntimeError) as exc:
        raise exc if isinstance(exc, WorkbookError) else WorkbookError(f"the workbook could not be read ({type(exc).__name__})") from exc
