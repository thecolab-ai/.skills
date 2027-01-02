#!/usr/bin/env python3
"""Run the CLI against trimmed fixtures, without the network. Used by both test scripts."""
from __future__ import annotations

import contextlib
import io
import json
import re
import zipfile
from pathlib import Path
from typing import Any, Callable
from xml.sax.saxutils import escape, quoteattr

import cli
import tablekit
from provenance import provenance  # noqa: F401  (kept importable for the contract test)

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
SPREADSHEET = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
OFFICE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def load(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def workbook(sheets: dict[str, dict[str, dict[str, Any]]]) -> bytes:
    """An .xlsx holding {sheet: {row: {column: value}}}, so the real reader is what gets tested."""
    strings: list[str] = []
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        listed, links = [], []
        for number, (name, rows) in enumerate(sheets.items(), 1):
            body = []
            for row, cells in sorted(rows.items(), key=lambda item: int(item[0])):
                out = []
                for col, value in cells.items():
                    if isinstance(value, str):
                        strings.append(value)
                        out.append(f'<c r="{col}{row}" t="s"><v>{len(strings) - 1}</v></c>')
                    else:
                        out.append(f'<c r="{col}{row}"><v>{value!r}</v></c>')
                body.append(f'<row r="{row}">{"".join(out)}</row>')
            archive.writestr(f"xl/worksheets/sheet{number}.xml",
                             f'<worksheet xmlns="{SPREADSHEET}"><sheetData>{"".join(body)}</sheetData></worksheet>')
            listed.append(f'<sheet name={quoteattr(name)} sheetId="{number}" r:id="rId{number}"/>')
            links.append(f'<Relationship Id="rId{number}" Target="worksheets/sheet{number}.xml"/>')
        archive.writestr("xl/workbook.xml", f'<workbook xmlns="{SPREADSHEET}" xmlns:r="{OFFICE}"><sheets>{"".join(listed)}</sheets></workbook>')
        archive.writestr("xl/_rels/workbook.xml.rels", f'<Relationships>{"".join(links)}</Relationships>')
        archive.writestr("xl/sharedStrings.xml", f'<sst xmlns="{SPREADSHEET}">' + "".join(
            f'<si><t xml:space="preserve">{escape(text)}</t></si>' for text in strings) + "</sst>")
    return buffer.getvalue()


def call(*argv: str, pages: Callable[[str], bytes], expect: int = 0) -> dict[str, Any]:
    """Run one command with `pages` in place of the network and return its JSON."""
    real, tablekit.fetch = tablekit.fetch, pages
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            code = cli.main([*argv, "--json"])
    finally:
        tablekit.fetch = real
    payload = json.loads(out.getvalue())
    assert code == expect, (argv, code, payload.get("error"))
    assert "status" not in payload and isinstance(payload["results"], list)
    meta = payload["meta"]
    assert meta["source_url"].startswith("https://") and meta["publisher"] and re.fullmatch(r"[\d-]{10}T[\d:]{8}Z", meta["retrieved_at"])
    if expect:
        assert payload["results"] == [] and payload["error"]["code"] == expect
    else:
        assert "error" not in payload and meta["latest_data"] and meta["licence"] and isinstance(meta["warnings"], list)
    return payload


def as_text(*argv: str, pages: Callable[[str], bytes]) -> str:
    real, tablekit.fetch = tablekit.fetch, pages
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            assert cli.main(list(argv)) == 0
    finally:
        tablekit.fetch = real
    text = out.getvalue()
    assert "Source: " in text and "Retrieved: " in text and "Data: " in text
    return text


def broken(code: int, message: str = "network error: test") -> Callable[[str], bytes]:
    def pages(url: str) -> bytes:
        raise tablekit.Failure(code, message)
    return pages
