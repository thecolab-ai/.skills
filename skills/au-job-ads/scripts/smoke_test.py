#!/usr/bin/env python3
"""Replay a trimmed workbook and check live release coverage."""
from io import BytesIO
import json
from pathlib import Path
from xml.sax.saxutils import escape
import zipfile

import cli

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/rows.json").read_text())
INDEX = """<html><p>Internet Vacancies, ANZSCO4 Occupations, States and Territories - April 2006</p>
<a href="/sites/default/files/2006-05/internet_vacancies_anzsco4_occupations_states_and_territories_-_april_2006.xlsx" download>Download</a></html>"""
NS = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'


def sample(rows=ROWS, edit=lambda xml: xml):
    strings = ["three month moving average ... not been trended or seasonally adjusted ... suppressed"]
    xml = []
    for i, row in enumerate(rows, 1):
        xml.append(f'<row r="{i}">')
        for col, raw in zip("ABCDE", row):
            if raw is None:
                continue
            kind = ""
            if col in "ABC" or raw == ".":
                if raw not in strings:
                    strings.append(raw)
                raw = strings.index(raw)
                kind = ' t="s"'
            xml.append(f'<c r="{col}{i}"{kind}><v>{raw}</v></c>')
        xml.append("</row>")
    blob = BytesIO()
    with zipfile.ZipFile(blob, "w") as archive:
        archive.writestr("xl/workbook.xml", f'<workbook {NS} xmlns:r="{cli.REL[1:-3]}"><sheets>'
                         '<sheet name="Notes" r:id="rId1"/><sheet name="4 digit 3 month average" r:id="rId2"/>'
                         '</sheets></workbook>')
        archive.writestr("xl/_rels/workbook.xml.rels", '<Relationships>'
                         '<Relationship Id="rId1" Target="worksheets/sheet1.xml"/>'
                         '<Relationship Id="rId2" Target="worksheets/sheet2.xml"/></Relationships>')
        archive.writestr("xl/sharedStrings.xml", f'<sst {NS}>' + ''.join(
            f'<si><t>{escape(t)}</t></si>' for t in strings) + '</sst>')
        archive.writestr("xl/worksheets/sheet1.xml", f'<worksheet {NS}><c r="B8" t="s"><v>0</v></c></worksheet>')
        archive.writestr("xl/worksheets/sheet2.xml", edit(f'<worksheet {NS}><dimension ref="A1:E{len(rows)}"/>'
                         '<sheetData>' + ''.join(xml) + '</sheetData></worksheet>'))
    return blob.getvalue()


def fixture():
    rows, m = cli.parse(sample(), cli.date(2006, 4, 1), "2006-03")
    assert not m["partial"] and len(rows) == len(ROWS) - 1, m
    assert rows[0]["average_ads"] == 214668.93457
    assert sum(r["suppressed"] for r in rows) == 9
    assert any(r["state"] == "WA" and r["average_ads"] == 0.02417 for r in rows)


def main():
    fixture()
    print("[PASS] fixture: totals, small counts and suppression")
    data = cli.run([])
    if "error" in data:
        error = data["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    m = data["meta"]
    assert all(r["is_total"] for r in data["results"])
    print("[PASS] live:", m["latest_data"], m["total"], "source rows,", m["skipped_count"], "skipped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
