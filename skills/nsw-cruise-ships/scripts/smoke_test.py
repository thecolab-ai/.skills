#!/usr/bin/env python3
"""Check the workbook schema and one live schedule."""
import io
import json
import sys
import zipfile
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape

import cli

NOW = datetime.fromisoformat("2026-12-23T09:00:00+00:00")


def workbook(change=None):
    data = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    rows = [data["headings"], *data["rows"]]
    if change:
        change(rows)
    ns = cli.NS[1:-1]
    sheet = []
    strings = []
    for i, row in enumerate(rows, 1):
        sheet.append(f'<row r="{i}">')
        for col, value in zip("ABCDEFGH", row):
            kind = ""
            if isinstance(value, str):
                kind = ' t="s"'
                strings.append(f"<si><t>{escape(value)}</t></si>")
                value = len(strings) - 1
            sheet.append(f'<c r="{col}{i}"{kind}><v>{value}</v></c>')
        sheet.append("</row>")
    fp = io.BytesIO()
    with zipfile.ZipFile(fp, "w") as z:
        z.writestr("xl/workbook.xml", f'<workbook xmlns="{ns}"><workbookPr date1904="0"/>'
                   '<sheets><sheet name="Sheet"/></sheets></workbook>')
        z.writestr("xl/sharedStrings.xml", f'<sst xmlns="{ns}">{"".join(strings)}</sst>')
        z.writestr("xl/worksheets/sheet1.xml", f'<worksheet xmlns="{ns}"><sheetData>'
                   f'{"".join(sheet)}</sheetData></worksheet>')
        z.writestr("docProps/core.xml", '<props xmlns="http://purl.org/dc/terms/">'
                   '<created>2026-12-23T08:30:00Z</created></props>')
    return fp.getvalue()


def fixture():
    issued, rows = cli.parse(workbook(), NOW)
    assert issued == "2026-12-23T08:30:00Z" and len(rows) == 2
    assert rows[0]["arrival"] == "2026-12-24T06:00+11:00"
    assert rows[1]["departure"].endswith("T18:00+10:00")


def main():
    fixture()
    print("[PASS] fixture workbook dates and NSW summer/winter offsets")
    data = cli.lookup(["--port", "sydney", "--limit", "3"])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP]", data["error"]["message"])
            return 0
        print("[FAIL]", data["error"]["message"])
        return 1
    assert len(data["results"]) == 3 and data["meta"]["total"] > 3 and data["meta"]["truncated"]
    assert all(r["berth"] and r["vessel"] for r in data["results"])
    print("[PASS] live Sydney schedule", data["meta"]["total"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
