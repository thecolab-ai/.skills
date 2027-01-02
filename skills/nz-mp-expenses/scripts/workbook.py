#!/usr/bin/env python3
"""Read the cached cell values of an .xlsx workbook with the standard library."""
from __future__ import annotations

import io
import posixpath
import re
import xml.etree.ElementTree as ET
import zipfile

MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
LIMIT = 40_000_000
UNSAVED = "#formula without a saved value"


def column(ref: str) -> int:
    number = 0
    for letter in re.match(r"[A-Z]+", ref)[0]:
        number = number * 26 + ord(letter) - 64
    return number - 1


class Workbook:
    def __init__(self, data: bytes):
        self.zip = zipfile.ZipFile(io.BytesIO(data))
        self.names = set(self.zip.namelist())
        self.strings = []
        if "xl/sharedStrings.xml" in self.names:
            for item in self._xml("xl/sharedStrings.xml").findall(MAIN + "si"):
                # Phonetic runs (rPh) are not part of the displayed text.
                runs = item.findall(MAIN + "t") + item.findall(f"{MAIN}r/{MAIN}t")
                self.strings.append("".join(run.text or "" for run in runs))
        links = {r.get("Id"): r.get("Target") for r in self._xml("xl/_rels/workbook.xml.rels")}
        self.sheets = {}
        for sheet in self._xml("xl/workbook.xml").iter(MAIN + "sheet"):
            target = links[sheet.get(REL + "id")]
            path = target.lstrip("/") if target.startswith("/") else posixpath.normpath("xl/" + target)
            self.sheets[sheet.get("name")] = path

    def _xml(self, name: str) -> ET.Element:
        if self.zip.getinfo(name).file_size > LIMIT:
            raise ValueError(f"workbook part {name} is too large")
        data = self.zip.read(name)
        if b"<!DOCTYPE" in data[:2000] or b"<!ENTITY" in data[:2000]:
            raise ValueError("unexpected XML declarations in the workbook")
        return ET.fromstring(data)

    def rows(self, sheet: str) -> list[tuple[int, dict[int, str | float]]]:
        """(row number, {column index: value}) without empty cells. Numbers are floats."""
        out = []
        for row in self._xml(self.sheets[sheet]).iter(MAIN + "row"):
            cells = {}
            for cell in row.findall(MAIN + "c"):
                kind, value = cell.get("t"), cell.find(MAIN + "v")
                if kind == "inlineStr":
                    content = "".join(t.text or "" for t in cell.iter(MAIN + "t"))
                elif value is None or value.text is None:
                    if cell.find(MAIN + "f") is not None:
                        cells[column(cell.get("r"))] = UNSAVED
                    continue
                elif kind == "s":
                    content = self.strings[int(value.text)]
                elif kind in ("str", "e"):
                    content = value.text
                else:
                    content = float(value.text)
                if content != "":
                    cells[column(cell.get("r"))] = content
            out.append((int(row.get("r")), cells))
        return out
