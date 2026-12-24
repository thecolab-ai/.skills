#!/usr/bin/env python3
"""Replay extracts from three worksheets and check the latest live survey."""
from io import BytesIO
import json
from pathlib import Path
from xml.sax.saxutils import escape
import zipfile

import cli

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/months.json").read_text())
INDEX = """<html><h3>November 2026 overview:</h3>
<p class="fileName">Recruitment Insights Report - November 2026 data file</p>
<a href="/sites/default/files/2026-12/recruitment_insights_report_-_november_2026_data_file.xlsx" download>Download</a></html>"""


def sample(rows=ROWS):
    strings, sheets, links = [], [], []
    names = {"2": "1.1 Recruitment Rate (M)", "8": "3.1 Recruitment Difficulty (M)", "11": "4.1 Expected Increase (M)"}
    blob = BytesIO()
    with zipfile.ZipFile(blob, "w") as archive:
        for i, contents in rows.items():
            sheets.append(f'<sheet name="{names[i]}" r:id="rId{i}"/>')
            links.append(f'<Relationship Id="rId{i}" Target="worksheets/sheet{i}.xml"/>')
            xml = []
            for row in contents:
                xml.append(f'<row r="{next(iter(row))[1:]}">')
                for ref, raw in row.items():
                    if ref == "A1":
                        xml.append(f'<c r="A1" t="str"><f>Information!A2</f><v>{escape(raw)}</v></c>')
                    elif raw[0].isdigit() and "%" not in raw:
                        xml.append(f'<c r="{ref}"><v>{raw}</v></c>')
                    else:
                        strings.append(raw)
                        xml.append(f'<c r="{ref}" t="s"><v>{len(strings)-1}</v></c>')
                xml.append("</row>")
            archive.writestr(f"xl/worksheets/sheet{i}.xml", "<worksheet><sheetData>" + "".join(xml)
                             + "</sheetData></worksheet>")
        archive.writestr("xl/workbook.xml", '<workbook xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                         '<sheets>' + "".join(sheets) + '</sheets></workbook>')
        archive.writestr("xl/_rels/workbook.xml.rels", "<Relationships>" + "".join(links) + "</Relationships>")
        archive.writestr("xl/sharedStrings.xml", "<sst>" + "".join(f"<si><t>{escape(t)}</t></si>" for t in strings) + "</sst>")
    return blob.getvalue()


def fixture():
    rows, skipped = cli.select(cli.read_book(sample()), "November 2026", cli.date(2026, 11, 1))
    assert not skipped and len(rows) == 15
    assert [r["percent"] for r in rows if r["group"] == "Australia"] == [47, 45, 20]
    assert rows[5]["base"] == "All recruiting employers"


def main():
    fixture()
    print("[PASS] fixture totals and bases")
    data = cli.run([])
    if "error" in data:
        error = data["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    m = data["meta"]
    assert m["total"] == 15 and m["returned"] > 0
    print("[PASS] live", m["latest_data"], m["returned"], "observations,", m["skipped_count"], "skipped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
