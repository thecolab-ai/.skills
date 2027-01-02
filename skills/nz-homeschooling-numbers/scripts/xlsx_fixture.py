#!/usr/bin/env python3
"""Test helper: turn cells kept as JSON into an .xlsx file, so that the fixtures stay readable."""
from __future__ import annotations

import io
import json
import re
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
LINKS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def load(path: Path) -> dict[str, dict[str, str]]:
    return json.loads(path.read_text(encoding="utf-8"))


def make(sheets: dict[str, dict[str, str]], hidden: tuple[str, ...] = ()) -> bytes:
    """`sheets` maps a sheet name to its cells by address, such as {"A1": "Total"}. Numbers become number cells."""
    strings: list[str] = []
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as book:
        listed, linked = [], []
        for place, (name, cells) in enumerate(sheets.items(), 1):
            rows: dict[int, list[str]] = {}
            for address, value in cells.items():
                row = rows.setdefault(int(re.sub(r"\D", "", address)), [])
                if re.fullmatch(r"-?\d+(?:\.\d+)?(?:E-?\d+)?", value):
                    row.append(f'<c r="{address}"><v>{value}</v></c>')
                elif value.startswith("#"):
                    row.append(f'<c r="{address}" t="e"><v>{escape(value)}</v></c>')
                else:
                    row.append(f'<c r="{address}" t="s"><v>{len(strings)}</v></c>')
                    strings.append(value)
            body = "".join(f'<row r="{n}">{"".join(row)}</row>' for n, row in sorted(rows.items()))
            book.writestr(f"xl/worksheets/sheet{place}.xml", f'<worksheet xmlns="{MAIN}"><sheetData>{body}</sheetData></worksheet>')
            state = ' state="hidden"' if name in hidden else ""
            listed.append(f'<sheet name="{escape(name)}" sheetId="{place}"{state} r:id="rId{place}"/>')
            linked.append(f'<Relationship Id="rId{place}" Target="worksheets/sheet{place}.xml"/>')
        book.writestr("xl/workbook.xml", f'<workbook xmlns="{MAIN}" xmlns:r="{LINKS}"><sheets>{"".join(listed)}</sheets></workbook>')
        book.writestr("xl/_rels/workbook.xml.rels", f"<Relationships>{''.join(linked)}</Relationships>")
        book.writestr("xl/sharedStrings.xml", f'<sst xmlns="{MAIN}">' + "".join(
            f'<si><t xml:space="preserve">{escape(text)}</t></si>' for text in strings) + "</sst>")
    return out.getvalue()
