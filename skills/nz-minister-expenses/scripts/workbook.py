#!/usr/bin/env python3
"""Reads the visible cells of an .xlsx file, using the values the publisher's spreadsheet program saved."""
from __future__ import annotations

import io
import posixpath
import re
import zipfile
from xml.etree import ElementTree

from common import SourceError

MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
LIMIT = 20_000_000


def column(letters: str) -> int:
    number = 0
    for letter in letters:
        number = number * 26 + ord(letter) - 64
    return number


def sheets(data: bytes) -> list[tuple[str, list[dict]]]:
    """(sheet name, rows) for each sheet that is not hidden. A row is {"hidden": bool, "cells": {column: text}}."""
    try:
        book = zipfile.ZipFile(io.BytesIO(data))
        names = set(book.namelist())

        def part(name: str) -> ElementTree.Element:
            if book.getinfo(name).file_size > LIMIT:
                raise SourceError("the workbook is far larger than expected")
            text = book.read(name)
            if b"<!DOCTYPE" in text[:2000]:
                raise SourceError("the workbook holds an unexpected document type")
            return ElementTree.fromstring(text)

        shared = []
        if "xl/sharedStrings.xml" in names:
            shared = ["".join(piece.text or "" for piece in item.iter(MAIN + "t"))
                      for item in part("xl/sharedStrings.xml").findall(MAIN + "si")]
        targets = {item.get("Id"): item.get("Target") for item in part("xl/_rels/workbook.xml.rels")}
        found = []
        for sheet in part("xl/workbook.xml").iter(MAIN + "sheet"):
            target = targets.get(sheet.get(REL), "")
            path = target.lstrip("/") if target.startswith("/") else posixpath.normpath("xl/" + target)
            if sheet.get("state", "visible") != "visible" or path not in names:
                continue
            rows = []
            for row in part(path).iter(MAIN + "row"):
                cells = {}
                for cell in row.findall(MAIN + "c"):
                    value, kind = cell.find(MAIN + "v"), cell.get("t")
                    if kind == "s" and value is not None:
                        text = shared[int(value.text)]
                    elif kind == "inlineStr":
                        text = "".join(piece.text or "" for piece in cell.iter(MAIN + "t"))
                    else:
                        text = value.text if value is not None and value.text else ""
                    if text.strip():
                        cells[column(re.match(r"[A-Z]+", cell.get("r"))[0])] = " ".join(text.split())
                rows.append({"hidden": row.get("hidden") == "1", "cells": cells})
            found.append((sheet.get("name"), rows))
        return found
    except (zipfile.BadZipFile, KeyError, IndexError, TypeError, ElementTree.ParseError) as exc:
        raise SourceError(f"the workbook could not be read ({type(exc).__name__})") from None
