#!/usr/bin/env python3
"""Build a small offline workbook, then check one AOFM auction."""
import io
import json
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"
PAGE = (FIXTURES / "release.html").read_text(encoding="utf-8")


def workbook(kind):
    rows = json.loads((FIXTURES / "tables.json").read_text(encoding="utf-8"))[kind]
    data = io.BytesIO()
    strings = ET.Element("sst")
    root = ET.Element("worksheet")
    sheet = ET.SubElement(root, "sheetData")
    for i, fields in enumerate(rows, 1):
        row = ET.SubElement(sheet, "row", r=str(i))
        for col, value in fields.items():
            cell = ET.SubElement(row, "c", r=f"{col}{i}")
            if i <= 3 or col == "B" or value.startswith("AU"):
                if kind != "bonds":
                    cell.set("t", "inlineStr")
                    ET.SubElement(ET.SubElement(cell, "is"), "t").text = value
                    continue
                cell.set("t", "s")
                ET.SubElement(ET.SubElement(strings, "si"), "t").text = value
                value = str(len(strings) - 1)
            ET.SubElement(cell, "v").text = value
    with zipfile.ZipFile(data, "w") as archive:
        archive.writestr("xl/workbook.xml", '<workbook><sheets><sheet name="Transactions"/></sheets></workbook>')
        archive.writestr("xl/worksheets/sheet1.xml", ET.tostring(root))
        if len(strings):
            archive.writestr("xl/sharedStrings.xml", ET.tostring(strings))
    return data.getvalue()


def check_fixture():
    raw = workbook("bonds")
    rows = cli.parse(raw, "bonds", cli.date(2026, 12, 23))
    assert len(rows) == 2 and rows[0]["number"] == "TB1728"
    assert rows[1]["coverage_ratio"] == 4.19 and rows[1]["bids_aud"] == 4190000000
    return raw


def main():
    check_fixture()
    print("[PASS] fixture nominal and green bond tenders")
    result = cli.lookup(["notes"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert result["meta"]["total"] > result["meta"]["returned"] > 0
    assert all(r["held"] == result["meta"]["latest_data"] for r in result["results"])
    print("[PASS] live Treasury Notes", result["meta"]["latest_data"], result["meta"]["returned"], "lines")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
