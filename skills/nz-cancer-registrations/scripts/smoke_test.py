#!/usr/bin/env python3
"""Check a trimmed workbook and one historical year."""
import io
import json
from pathlib import Path
import xml.etree.ElementTree as ET
import zipfile

import cli

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))


def book(rows=SAMPLE, dimension=None, name="Common_cancers_over_time"):
    sheet = ET.Element("worksheet")
    last = "ABCDEFGHI"[len(rows[0]) - 1]
    ET.SubElement(sheet, "dimension", ref=dimension or f"A1:{last}{len(rows)}")
    data = ET.SubElement(sheet, "sheetData")
    strings = ET.Element("sst")
    for number, values in enumerate(rows, 1):
        row = ET.SubElement(data, "row", r=str(number))
        for col, value in zip("ABCDEFGHI", values):
            cell = ET.SubElement(row, "c", r=f"{col}{number}")
            if number == 1 or col not in "ADF":
                cell.set("t", "s")
                ET.SubElement(ET.SubElement(strings, "si"), "t").text = value
                value = str(len(strings) - 1)
            ET.SubElement(cell, "v").text = value
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as out:
        out.writestr("xl/workbook.xml", '<workbook xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                     f'<sheets><sheet name="{name}" r:id="rId6"/></sheets></workbook>')
        out.writestr("xl/_rels/workbook.xml.rels", '<Relationships><Relationship Id="rId6" '
                     'Target="worksheets/sheet6.xml"/></Relationships>')
        out.writestr("xl/sharedStrings.xml", ET.tostring(strings))
        out.writestr("xl/worksheets/sheet6.xml", ET.tostring(sheet))
    return buf.getvalue()


def fixtures():
    rows, skipped, uneven = cli.workbook(book(), cli.nztime.now().date())
    assert len(rows) == 16 and not skipped and not uneven
    assert rows[-1]["sex"] == "AllSex" and rows[-1]["district"] == "West Coast"
    assert rows[-1]["registrations"] == 26 and rows[-1]["population"] == 34260
    assert rows[-1]["rate_per_100000"] == 31.9 and rows[-1]["lower_interval"] == 24.7
    assert rows[1]["registrations"] == 4 and rows[1]["rate_marker"] == "S"
    assert rows[1]["rate_per_100000"] is rows[1]["upper_interval"] is None


def main():
    fixtures()
    print("[PASS] fixture: registered tumours, sex-specific rows and withheld rates")
    data = cli.lookup(["--year", "2023", "--json"])
    if "error" in data:
        error = data["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    meta = data["meta"]
    assert not meta["skipped"] and {r["sex"] for r in data["results"]} == set(cli.SEX.values())
    print("[PASS] live: national rows", meta["returned"], "workbook rows", meta["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
