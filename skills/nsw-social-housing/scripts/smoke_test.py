#!/usr/bin/env python3
"""Check suppression and district pairing offline, then one live report."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from xml.etree import ElementTree as ET
import zipfile

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
LABEL = {"zones": "30 November 2026", "medians": "September 2026"}


def workbook(rows):
    stream = io.BytesIO()
    strings = ET.Element("sst")
    table = ET.Element("worksheet")
    for number, row in enumerate(rows, 1):
        parent = ET.SubElement(table, "row", r=str(number))
        for col, value in row.items():
            cell = ET.SubElement(parent, "c", r=f"{col}{number}")
            if not value.replace(".", "", 1).isdecimal():
                cell.set("t", "s")
                ET.SubElement(ET.SubElement(strings, "si"), "t").text = value
                value = str(len(strings) - 1)
            ET.SubElement(cell, "v").text = value
    with zipfile.ZipFile(stream, "w") as archive:
        archive.writestr("xl/workbook.xml", "<workbook><sheets><sheet/></sheets></workbook>")
        archive.writestr("xl/sharedStrings.xml", ET.tostring(strings))
        archive.writestr("xl/worksheets/sheet1.xml", ET.tostring(table))
    return stream.getvalue()


def check_fixture():
    rows, _ = cli.parse(workbook(SAMPLE["zones"]), "zones", LABEL["zones"])
    assert rows[0]["priority"] == "<5" and rows[0]["total"] == "NP"
    assert rows[1]["priority"] is None and rows[3]["general"] is None
    rows, _ = cli.parse(workbook(SAMPLE["medians"]), "medians", LABEL["medians"])
    assert rows[0] == {"district": "Northern District", "priority": 4.9, "general": 14.9}
    print("[PASS] fixture suppression, blanks and district pairing")


def main():
    check_fixture()
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["zones", "--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print(f"[SKIP] live zones exit {code}")
        return 0
    if code:
        print("[FAIL]", data["error"]["message"])
        return 1
    assert data["meta"]["matched"] == len(data["results"]) > 1
    assert data["results"][-1]["code"] == "NSW"
    print("[PASS] live zone rows including NSW", len(data["results"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
