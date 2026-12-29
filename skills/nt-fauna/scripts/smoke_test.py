#!/usr/bin/env python3
"""Check sparse workbook cells and one live name."""
from datetime import date
import io
import json
from pathlib import Path
import xml.etree.ElementTree as ET
import zipfile

import cli

SAMPLE = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"


def workbook(change=None):
    sheets = json.loads(SAMPLE.read_text())["sheets"]
    if change:
        change(sheets)
    raw = io.BytesIO()
    strings = ET.Element("sst")
    book = ET.Element("workbook")
    with zipfile.ZipFile(raw, "w") as archive:
        for index, name in enumerate((*cli.GROUPS, "classification"), 1):
            ET.SubElement(book, "sheet", name=name.upper())
            if name == "classification":
                entries = [{"A": "Classification of Wildlife"}, {"A": "VU", "B": "Vulnerable"},
                           {"A": "(int)", "B": "Introduced species"}]
            else:
                title, update, header, *records = sheets[str(index)]
                entries = [title, {}, update, {}, header, *records, {}]
            root = ET.Element("worksheet")
            data = ET.SubElement(root, "sheetData")
            for n, fields in enumerate(entries, 1):
                if fields is None:
                    continue
                row = ET.SubElement(data, "row", r=str(n))
                for col, value in fields.items():
                    cell = ET.SubElement(row, "c", r=f"{col}{n}", t="s")
                    ET.SubElement(cell, "v").text = str(len(strings))
                    ET.SubElement(ET.SubElement(strings, "si"), "t").text = value
            archive.writestr(f"xl/worksheets/sheet{index}.xml", ET.tostring(root))
        archive.writestr("xl/workbook.xml", ET.tostring(book))
        archive.writestr("xl/sharedStrings.xml", ET.tostring(strings))
    return raw.getvalue()


def fixture():
    updated, rows, skipped = cli.parse(workbook(), date(2026, 12, 23))
    assert updated == "2026-09-10" and {r["group"] for r in rows} == set(cli.GROUPS)
    by_name = {r["common_name"]: r for r in rows}
    assert by_name["Barramundi"]["introduced_status"] is None
    assert by_name["Cane Toad"]["introduced_status"] == "Introduced"
    assert by_name["Gouldian Finch"]["territory_code"] == "VU"
    assert by_name["Gouldian Finch"]["epbc_code"] == "EN"


def main():
    fixture()
    print("[PASS] fixture dates, sparse cells and separate classifications")
    data = cli.lookup(["--name", "Dugong dugon"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error)
        return 1
    assert any(r["species"] == "Dugong dugon" and r["group"] == "mammals" for r in data["results"])
    print("[PASS] live Dugong dugon", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
