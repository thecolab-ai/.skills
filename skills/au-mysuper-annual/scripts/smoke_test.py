#!/usr/bin/env python3
"""Build a small offline workbook, then check one APRA annual release."""
import io
import json
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"
PAGE = (FIXTURES / "release.html").read_text(encoding="utf-8")


def workbook():
    cells = json.loads((FIXTURES / "cells.json").read_text(encoding="utf-8"))
    data = io.BytesIO()
    strings = ET.Element("sst")
    root = ET.Element("worksheet")
    sheet = ET.SubElement(root, "sheetData")
    for i, fields in enumerate(cells, start=2):
        row = ET.SubElement(sheet, "row", r=str(i))
        for col, value in fields.items():
            cell = ET.SubElement(row, "c", r=f"{col}{i}")
            if i < 5 or i > 9 or col in "BCDEFGH":
                cell.set("t", "s")
                ET.SubElement(ET.SubElement(strings, "si"), "t").text = value
                value = str(len(strings) - 1)
            ET.SubElement(cell, "v").text = value
    with zipfile.ZipFile(data, "w") as archive:
        archive.writestr("xl/worksheets/sheet8.xml", ET.tostring(root, encoding="utf-8"))
        archive.writestr("xl/sharedStrings.xml", ET.tostring(strings, encoding="utf-8"))
    return data.getvalue()


def check_fixture():
    raw = workbook()
    rows, products = cli.parse(raw, 2026)
    assert products == 3 and len(rows) == 4
    assert rows[0]["net_return_percent_pa"]["10"] == "8.27"
    assert rows[0]["total_fees_and_costs_percent"] == "0.69"
    assert rows[1]["stage"] == "CFS Lifestage (2005-2009)" and rows[1]["net_return_percent_pa"]["5"] is None
    assert "gross of tax" in rows[-1]["note"]
    return raw


def main():
    check_fixture()
    print("[PASS] fixture single strategy, lifecycle, blank returns and caveat")
    result = cli.lookup(["AustralianSuper"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert result["meta"]["total"] >= result["meta"]["products"] > 1
    assert any("AustralianSuper" in row["fund"] for row in result["results"])
    print("[PASS] live APRA MySuper", result["meta"]["latest_data"], result["meta"]["products"], "products")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
