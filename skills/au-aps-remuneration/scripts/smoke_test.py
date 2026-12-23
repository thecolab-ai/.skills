#!/usr/bin/env python3
"""Replay real Graduate and APS 6 rows in a trimmed workbook."""
from io import BytesIO
import json
from pathlib import Path
from unittest.mock import patch
from xml.sax.saxutils import escape
import zipfile

import cli

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/components.json").read_text())
INDEX = '<a href="/remuneration-reports/aps-remuneration-data-31-december-2025">APS Remuneration Data 31 December 2025</a></html>'
REPORT = '''APS Remuneration Data 31 December 2025
<div>Published</div><div><time datetime="2026-08-07T12:00:00Z">7 August 2026</time></div>
<a href="/appendix-3-data-tables" hreflang="en">Appendix 3: Data tables</a></html>'''
APPENDIX = '<a href="/sites/default/files/2026-07/2025%20Remuneration%20Data%20Tables%201-37.xlsx">Download</a></html>'
HEADINGS = ["Number of\nemployees", "Min", "P5", "Q1", "Median", "Q3", "P95", "Max", "Average"]
NS = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'


def sample(edit=lambda s: s):
    strings = []
    tabs, links = [], []
    def cell(ref, text):
        if text.strip().isdecimal() or text.replace(".", "").isdecimal():
            return f'<c r="{ref}"><v>{text}</v></c>'
        strings.append(text)
        return f'<c r="{ref}" t="s"><v>{len(strings)-1}</v></c>'

    blob = BytesIO()
    with zipfile.ZipFile(blob, "w") as archive:
        for i, level, short in [(26, "Graduate", "Grad"), (32, "APS 6", "APS6")]:
            tabs.append(f'<sheet name="Table {i} - {short}" r:id="rId{i}"/>')
            links.append(f'<Relationship Id="rId{i}" Target="worksheets/sheet{i}.xml"/>')
            title = f"Table {i}: Remuneration findings by classification, 2025"
            rows = {1: [title], 2: [level], 4: [" "] + HEADINGS, **dict(enumerate(ROWS[level], 5))}
            content = []
            for n, vals in rows.items():
                fields = "".join(cell(c + str(n), v) for c, v in zip("ABCDEFGHIJ", vals))
                content.append(f'<row r="{n}">{fields}</row>')
            sheet = f'<worksheet {NS}><sheetData>' + "".join(content) + "</sheetData></worksheet>"
            archive.writestr(f"xl/worksheets/sheet{i}.xml", edit(sheet) if i == 32 else sheet)
        archive.writestr("xl/workbook.xml", f'<workbook {NS} '
                         'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
                         + "".join(tabs) + '</sheets></workbook>')
        archive.writestr("xl/_rels/workbook.xml.rels", '<Relationships>' + "".join(links) + '</Relationships>')
        archive.writestr("xl/sharedStrings.xml", f'<sst {NS}>' + ''.join(
            f'<si><t>{escape(t)}</t></si>' for t in strings) + '</sst>')
    return blob.getvalue()


def fixture():
    with patch.object(cli, "LEVELS", list(ROWS)):
        rows, meta = cli.parse(sample(), "2025")
    assert len(rows) == 10 and not meta["partial"], meta
    assert rows[0]["median"] == 79176 and rows[5]["average"] == 107226
    assert rows[5]["median"] == 108092 and rows[5]["employees"] == 47297
    assert rows[6]["employees"] == 0 and rows[6]["median"] is None


def main():
    fixture()
    print("[PASS] fixture: employee counts, empty amounts and distributions")
    data = cli.run([])
    if "error" in data:
        error = data["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    m = data["meta"]
    assert data["results"] and all(r["component"].casefold() == "base salary" for r in data["results"])
    print("[PASS] live:", m["latest_data"], m["returned"], "base salary rows,", m["skipped_count"], "skipped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
