#!/usr/bin/env python3
"""Build a small offline workbook, then check one ABS quarterly release."""
import io
import json
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"
PAGE = (FIXTURES / "release.html").read_text(encoding="utf-8")


def workbook():
    cells = json.loads((FIXTURES / "data1.json").read_text(encoding="utf-8"))
    data = io.BytesIO()
    strings = ET.Element("sst")
    root = ET.Element("worksheet")
    sheet = ET.SubElement(root, "sheetData")
    for i, fields in cells.items():
        row = ET.SubElement(sheet, "row", r=str(i))
        for col, value in fields.items():
            cell = ET.SubElement(row, "c", r=f"{col}{i}")
            if int(i) < 8 or (int(i) == 8 and col == "A"):
                cell.set("t", "s")
                ET.SubElement(ET.SubElement(strings, "si"), "t").text = value
                value = str(len(strings) - 1)
            ET.SubElement(cell, "v").text = value
    with zipfile.ZipFile(data, "w") as archive:
        archive.writestr("xl/worksheets/sheet2.xml", ET.tostring(root, encoding="utf-8"))
        archive.writestr("xl/sharedStrings.xml", ET.tostring(strings, encoding="utf-8"))
    return data.getvalue()


def check_fixture():
    raw = workbook()
    rows = cli.parse(raw, "2026-09", "2026-09")
    assert len(rows) == 15 and rows[0]["area"] == "Sydney"
    assert rows[0]["house_median_aud_thousands"] == "501.5" and rows[0]["house_transfers"] == 121
    assert rows[-1]["attached_median_aud_thousands"] == "530.5" and rows[-1]["attached_transfers"] == 150
    return raw


def main():
    check_fixture()
    print("[PASS] fixture 15 areas and four transfer series each")
    result = cli.lookup([])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert len(result["results"]) == result["meta"]["total"] == 15
    assert result["meta"]["preliminary"]
    print("[PASS] live ABS transfers", result["meta"]["latest_data"], "15 areas")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
