#!/usr/bin/env python3
"""Read the cell values of an .xlsx workbook with the standard library."""
from __future__ import annotations

import io
import posixpath
import re
import zipfile
from typing import Iterator
from xml.etree import ElementTree

from support import changed

MAX_PART = 200 * 1024 * 1024
RELATION = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"


def local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


class Workbook:
    def __init__(self, body: bytes, name: str) -> None:
        self.name = name
        try:
            self.zip = zipfile.ZipFile(io.BytesIO(body))
            root = ElementTree.fromstring(self._part("xl/workbook.xml"))
            targets = {rel.get("Id"): rel.get("Target") or "" for rel in ElementTree.fromstring(self._part("xl/_rels/workbook.xml.rels"))}
            self.sheets = {
                sheet.get("name"): self._path(targets[sheet.get(RELATION)])
                for sheet in root.iter() if local(sheet.tag) == "sheet"
            }
            self.shared = self._shared()
        except (zipfile.BadZipFile, KeyError, ElementTree.ParseError) as exc:
            raise changed(f"{name} is not a readable workbook: {type(exc).__name__}: {exc}") from exc

    @staticmethod
    def _path(target: str) -> str:
        return target.lstrip("/") if target.startswith("/") else posixpath.normpath(posixpath.join("xl", target))

    def _part(self, path: str) -> bytes:
        info = self.zip.getinfo(path)
        if info.file_size > MAX_PART:
            raise changed(f"{self.name} has an unexpectedly large part: {path}")
        data = self.zip.read(path)
        if b"<!DOCTYPE" in data[:2000]:
            raise changed(f"{self.name} is not a plain workbook")
        return data

    def _shared(self) -> list[str]:
        if "xl/sharedStrings.xml" not in self.zip.namelist():
            return []
        root = ElementTree.fromstring(self._part("xl/sharedStrings.xml"))
        out = []
        for item in root:
            # Phonetic hints sit in rPh; the visible text is in t, straight inside the item or inside runs.
            parts = [t.text or "" for child in item for t in ([child] if local(child.tag) == "t" else child if local(child.tag) == "r" else []) if local(t.tag) == "t"]
            out.append("".join(parts))
        return out

    def rows(self, sheet: str) -> Iterator[tuple[int, dict[int, str]]]:
        """(row number, {column number from 0: text}) for rows with any value. Numbers and dates stay as stored."""
        if sheet not in self.sheets:
            raise changed(f"{self.name} no longer has a sheet named {sheet!r}; it has {', '.join(self.sheets)}")
        try:
            stream = io.BytesIO(self._part(self.sheets[sheet]))
            count = 0
            for _event, node in ElementTree.iterparse(stream):
                if local(node.tag) != "row":
                    continue
                count += 1
                cells: dict[int, str] = {}
                for position, cell in enumerate(node):
                    if local(cell.tag) != "c":
                        continue
                    ref = re.match(r"[A-Z]+", cell.get("r") or "")
                    column = self._column(ref.group()) if ref else position
                    text = self._text(cell)
                    if text not in (None, ""):
                        cells[column] = text
                if cells:
                    yield int(node.get("r") or count), cells
                node.clear()
        except (zipfile.BadZipFile, KeyError, IndexError, ElementTree.ParseError) as exc:
            raise changed(f"{self.name} sheet {sheet!r} could not be read: {type(exc).__name__}: {exc}") from exc

    @staticmethod
    def _column(letters: str) -> int:
        value = 0
        for letter in letters:
            value = value * 26 + ord(letter) - 64
        return value - 1

    def _text(self, cell: ElementTree.Element) -> str | None:
        kind = cell.get("t")
        if kind == "inlineStr":
            return "".join(node.text or "" for node in cell.iter() if local(node.tag) == "t")
        value = next((node.text for node in cell if local(node.tag) == "v"), None)
        if value is None or kind == "e":  # an error such as #N/A is no value
            return None
        return self.shared[int(value)] if kind == "s" else value

    def table(self, sheet: str, columns: tuple[str, ...]) -> Iterator[dict[str, str | None]]:
        """Rows under a heading row that has all these columns. The heading is looked for in the first 30 rows."""
        heads: dict[str, int] | None = None
        for index, cells in self.rows(sheet):
            if heads is None:
                named = {" ".join(text.split()): column for column, text in cells.items()}
                if all(column in named for column in columns):
                    heads = {column: named[column] for column in columns}
                elif index > 30:
                    break
                continue
            yield {"_row": str(index), **{column: cells.get(position) for column, position in heads.items()}}
        if heads is None:
            raise changed(f"{self.name} sheet {sheet!r} no longer has the columns {', '.join(columns)}")
