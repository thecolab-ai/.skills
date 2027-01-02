"""Read cell values from an Excel workbook without third-party packages."""
from __future__ import annotations

import io
import re
import xml.etree.ElementTree as ET
import zipfile
import zlib

NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
MAX_PART = 40 * 1024 * 1024


class Changed(ValueError):
    pass


def squash(value) -> str:
    return " ".join(str(value or "").split())


def column(ref: str) -> int:
    number = 0
    for char in ref:
        number = number * 26 + ord(char) - 64
    return number


class Workbook:
    def __init__(self, body: bytes):
        try:
            self.zip = zipfile.ZipFile(io.BytesIO(body))
            self.strings = ["".join(t.text or "" for t in item.iter(NS + "t")) for item in self.part("xl/sharedStrings.xml").iter(NS + "si")]
            links = {r.get("Id"): r.get("Target") for r in self.part("xl/_rels/workbook.xml.rels")}
            self.sheets = {s.get("name"): "xl/" + links[s.get(REL)].removeprefix("/xl/") for s in self.part("xl/workbook.xml").iter(NS + "sheet")}
        except (zipfile.BadZipFile, KeyError, ET.ParseError, zlib.error) as exc:
            raise Changed(f"the download is not a readable Excel workbook ({type(exc).__name__})") from None

    def part(self, name: str) -> ET.Element:
        if self.zip.getinfo(name).file_size > MAX_PART:
            raise Changed(f"{name} is too large to read safely")
        return ET.fromstring(self.zip.read(name))

    def sheet(self, wanted: str) -> dict[int, dict[int, str]]:
        """{row: {column number: text}} for the first sheet whose name starts as given."""
        path = next((path for name, path in self.sheets.items() if name.casefold().startswith(wanted.casefold())), None)
        if path is None:
            raise Changed(f"the workbook has no sheet named {wanted!r}")
        rows: dict[int, dict[int, str]] = {}
        for cell in self.part(path).iter(NS + "c"):
            value, ref = cell.find(NS + "v"), re.fullmatch(r"([A-Z]+)(\d+)", cell.get("r", ""))
            if value is None or value.text is None or not ref:
                continue
            text = self.strings[int(value.text)] if cell.get("t") == "s" else value.text
            if squash(text):
                rows.setdefault(int(ref[2]), {})[column(ref[1])] = squash(text)
        return rows
