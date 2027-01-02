"""Reads the rows of the sheets of an .xlsx file with the standard library."""
from __future__ import annotations

import io
import posixpath
import re
import zipfile
import xml.etree.ElementTree as ET

from common import SourceError

MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
RELATION = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
BIGGEST = 60_000_000


def column(reference: str) -> int:
    number = 0
    for letter in re.match(r"[A-Z]+", reference)[0]:
        number = number * 26 + ord(letter) - 64
    return number - 1


def rows_of(book: zipfile.ZipFile, target: str, shared: list[str]) -> list[list[str]]:
    rows = []
    for row in ET.fromstring(book.read(target)).iter(MAIN + "row"):
        cells = {}
        for cell in row.iter(MAIN + "c"):
            value = cell.find(MAIN + "v")
            text = value.text or "" if value is not None else ""
            if cell.get("t") == "s" and text:
                text = shared[int(text)]
            elif cell.get("t") == "inlineStr":
                text = "".join(part.text or "" for part in cell.iter(MAIN + "t"))
            if text.strip():
                cells[column(cell.get("r"))] = " ".join(text.split())
        rows.append([cells.get(place, "") for place in range(max(cells, default=-1) + 1)])
    return rows


def read(data: bytes, wanted: tuple[str, ...]) -> dict[str, list[list[str]]]:
    """The wanted sheets as rows of text. A missing sheet is an error, because its figures would be missing too."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as book:
            if sum(item.file_size for item in book.infolist()) > BIGGEST:
                raise SourceError("the workbook is far larger than expected")
            shared = ["".join(part.text or "" for part in item.iter(MAIN + "t"))
                      for item in ET.fromstring(book.read("xl/sharedStrings.xml"))]
            targets = {item.get("Id"): item.get("Target") for item in ET.fromstring(book.read("xl/_rels/workbook.xml.rels"))}
            sheets = {item.get("name").strip().casefold(): targets[item.get(RELATION)]
                      for item in ET.fromstring(book.read("xl/workbook.xml")).iter(MAIN + "sheet")}
            missing = [name for name in wanted if name.casefold() not in sheets]
            if missing:
                raise SourceError(f"the workbook has no sheet named {', '.join(missing)}")
            return {name: rows_of(book, posixpath.normpath(posixpath.join("/xl", sheets[name.casefold()])).lstrip("/"), shared)
                    for name in wanted}
    except (zipfile.BadZipFile, KeyError, ET.ParseError, IndexError, TypeError) as error:
        raise SourceError(f"the workbook cannot be read ({type(error).__name__})") from error
