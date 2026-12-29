#!/usr/bin/env python3
"""Build a small offline workbook, then check one APRA monthly release."""
import io
import json
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"
PAGE = (FIXTURES / "release.html").read_text(encoding="utf-8")


def workbook():
    cells = json.loads((FIXTURES / "tables.json").read_text(encoding="utf-8"))
    data = io.BytesIO()
    strings = ET.Element("sst")
    with zipfile.ZipFile(data, "w") as archive:
        for number, rows in cells.items():
            first = 3 if number == "6" else 2
            # Rebase the total row to this three-institution extract.
            for col in rows[-1].keys() - {"A"}:
                rows[-1][col] = str(round(sum(float(r[col]) for r in rows[first:-1]), 1))
            root = ET.Element("worksheet")
            sheet = ET.SubElement(root, "sheetData")
            for j, fields in enumerate(rows):
                i = j + 2 if j else 1
                row = ET.SubElement(sheet, "row", r=str(i))
                for col, value in fields.items():
                    cell = ET.SubElement(row, "c", r=f"{col}{i}")
                    if j < first or col == "A":
                        cell.set("t", "s")
                        ET.SubElement(ET.SubElement(strings, "si"), "t").text = value
                        value = str(len(strings) - 1)
                    ET.SubElement(cell, "v").text = value
            archive.writestr(f"xl/worksheets/sheet{number}.xml", ET.tostring(root, encoding="utf-8"))
        archive.writestr("xl/sharedStrings.xml", ET.tostring(strings, encoding="utf-8"))
    return data.getvalue()


def check_fixture():
    raw = workbook()
    rows = cli.parse(raw, cli.datetime(2026, 10, 1))
    assert len(rows) == 3
    assert rows[0]["deposits"]["Households"] == "478824.1"
    assert rows[1]["loans_and_finance_leases"]["Households - Housing: Investment"] == "73833.0"
    assert rows[2]["deposits"]["Total residents deposits"] == "671378.4"
    return raw


def main():
    check_fixture()
    print("[PASS] fixture three institutions and both resident tables")
    result = cli.lookup(["Commonwealth Bank"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert result["meta"]["total"] > result["meta"]["returned"] > 0
    assert any("Commonwealth Bank" in row["institution"] for row in result["results"])
    print("[PASS] live APRA", result["meta"]["latest_data"], result["meta"]["total"], "institutions")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
