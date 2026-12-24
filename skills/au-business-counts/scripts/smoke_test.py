#!/usr/bin/env python3
"""Recreate trimmed ABS cell data and check a live annual table."""
import io
import json
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"
PAGE = (FIXTURES / "release.html").read_text(encoding="utf-8")


def workbook():
    sheets = json.loads((FIXTURES / "counts.json").read_text(encoding="utf-8"))
    data = io.BytesIO()
    strings = ET.Element("sst")
    with zipfile.ZipFile(data, "w") as archive:
        for index, cells in sheets.items():
            root = ET.Element("worksheet")
            sheet = ET.SubElement(root, "sheetData")
            for i, fields in cells.items():
                row = ET.SubElement(sheet, "row", r=i)
                for col, value in fields.items():
                    cell = ET.SubElement(row, "c", r=f"{col}{i}")
                    if int(i) < 6 or col == "A":
                        cell.set("t", "s")
                        ET.SubElement(ET.SubElement(strings, "si"), "t").text = value
                        value = str(len(strings) - 1)
                    ET.SubElement(cell, "v").text = value
            archive.writestr(f"xl/worksheets/sheet{index}.xml", ET.tostring(root, encoding="utf-8"))
        archive.writestr("xl/sharedStrings.xml", ET.tostring(strings, encoding="utf-8"))
    return data.getvalue()


def check_fixture():
    raw = workbook()
    _, info = cli.release(PAGE, cli.datetime(2026, 12, 23).date())
    states = cli.parse(raw, info, "state", "2025-26")
    industries = cli.parse(raw, info, "industry", "2025-26")
    assert len(states) == 10 and len(industries) == 21
    for table in (states, industries):
        assert table[-1]["closing"] == 2814778 and table[-1]["entry_percent"] == "16.9"
        assert table[-2]["entry_percent"] is None
    return raw


def main():
    check_fixture()
    print("[PASS] fixture totals and unknown rates")
    result = cli.lookup(["state"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    total = result["results"][-1]
    assert total["group"] == "Australia" and total["closing"] > 0
    print("[PASS] live ABS business counts", result["meta"]["year"], total["closing"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
