#!/usr/bin/env python3
"""Replay trimmed projection rows and check the live workbook."""
from io import BytesIO
import json
from pathlib import Path
from xml.sax.saxutils import escape
import zipfile

import cli

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/rows.json").read_text())
INDEX = ('<html><a href="/sites/default/files/2026-12/JSA%20Detailed%20Employment%20'
         'Projections%20-%202026%20to%202036_1.xlsx">Download</a></html>')


def sample(classification="ANZSCO", rows=None, edit=lambda xml: xml, major=False):
    if rows is None:
        rows = ROWS[classification]
    strings, xml = [], []

    def add(n, row):
        xml.append(f'<row r="{n}">')
        for col, value in zip("ABCDEFGHIJKLM", row):
            if value is None:
                continue
            kind = ""
            if n < 10 or col in ("ABC" if major else "ABCDE"):
                strings.append(value)
                value = len(strings)-1
                kind = ' t="s"'
            elif value == "#DIV/0!":
                kind = ' t="e"'
            xml.append(f'<c r="{col}{n}"{kind}><v>{value}</v></c>')
        xml.append("</row>")

    periods = ["Feb 2026 ('000)", "Feb 2031 ('000)", "Feb 2036 ('000)"]
    changes = ["Level \n('000)", "%", "Level \n('000)", "%"]
    if major:
        tab = "Table_2 Major Occupation" if classification == "ANZSCO" else "Table_7 OSCA Major Occupation"
        add(6, [f"Employment Projections by Major Occupation Group ({classification} 1-digit level), Persons, Australia"])
        add(8, ["Occupation Level", "Occupation Code", "Occupation", "Baseline", "Projected", "Projected",
                "Share of Total Employment", None, None, "5-Year Change", None, "10-Year Change"])
        add(9, [None]*3 + periods + [None]*3 + changes)
        add(18, [None, None, "Total", "100", "106", "112", "1", "1", "1", "6", "0.06", "12", "0.12"])
    else:
        tab = cli.TABS[classification]
        add(6, [f"Table 6 - Employment Projections by Occupation Unit Group ({classification} 4-digit level), Persons, Australia"])
        add(8, ["Occupation Level", "NFD Indicator", classification + " Code", "Occupation", "Skill level 1",
                "Baseline", "Projected", "Projected", "5-Year Change", None, "10-Year Change"])
        add(9, [None]*5 + periods + changes)
        for n, row in enumerate(rows, 10):
            add(n, row)
        end = 10 + len(rows)
        if classification == "ANZSCO":
            add(end, [])
            end += 1
        add(end, ["1. Skill levels are determined at a lower level of occupation than covered in these projections."])
    blob = BytesIO()
    with zipfile.ZipFile(blob, "w") as archive:
        archive.writestr("xl/workbook.xml", '<workbook xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                         f'<sheets><sheet name="{tab}" r:id="rId3"/></sheets></workbook>')
        archive.writestr("xl/_rels/workbook.xml.rels", '<Relationships><Relationship Id="rId3" '
                         'Target="worksheets/sheet8.xml"/></Relationships>')
        archive.writestr("xl/sharedStrings.xml", edit("<sst>" + "".join(f"<si><t>{escape(t)}</t></si>"
                                                                      for t in strings) + "</sst>"))
        archive.writestr("xl/worksheets/sheet8.xml", edit("<worksheet><sheetData>" + "".join(xml)
                                                         + "</sheetData></worksheet>"))
    return blob.getvalue()


def fixture():
    rows, m = cli.parse(sample(), "ANZSCO", 2026)
    assert m["total"] == 4 and not m["partial"] and rows[1]["five_year_change_pct"] == -3.3146
    assert rows[2]["code"] == "2544" and rows[2]["baseline_thousands"] == 366.357857
    rows, m = cli.parse(sample("OSCA"), "OSCA", 2026)
    assert m["total"] == 5 and not m["partial"] and rows[2]["code"] == "2654"
    assert rows[3]["ten_year_change_pct"] is None and rows[3]["baseline_thousands"] == 0


def main():
    fixture()
    print("[PASS] fixture: both classifications, decline and zero baseline")
    data = cli.run(["OSCA"])
    if "error" in data:
        error = data["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    m = data["meta"]
    assert m["returned"] + m["skipped_count"] == m["total"] and m["returned"]
    print("[PASS] live:", m["latest_data"], m["total"], "source rows,", m["skipped_count"], "skipped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
