#!/usr/bin/env python3
"""Check workbook layout offline and the latest report live."""
import io
import json
from pathlib import Path
import xml.etree.ElementTree as ET
import zipfile

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())


def workbook(**overrides):
    cells = SAMPLE["headers"].copy()
    for i, columns in enumerate(cli.COLUMNS):
        for month in range(1, 6):
            for ytd in (0, 1):
                scale = (month if ytd else 1) * (6 if i == 6 else 1)
                for col, value in zip(columns, [100*scale, 110*scale, 0.1]):
                    cells[col+str(9+2*month+ytd)] = value
    cells.update(overrides)
    strings = ET.Element("sst")
    root = ET.Element("worksheet")
    sheet = ET.SubElement(root, "sheetData")
    for number in range(1, 36):
        row = ET.SubElement(sheet, "row", r=str(number))
        for coord, value in cells.items():
            if coord.rstrip("0123456789")+str(number) != coord or value is None:
                continue
            c = ET.SubElement(row, "c", r=coord)
            if isinstance(value, str):
                c.set("t", "s")
                ET.SubElement(ET.SubElement(strings, "si"), "t").text = value
                value = len(strings)-1
            ET.SubElement(c, "v").text = str(value)
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        archive.writestr("xl/sharedStrings.xml", ET.tostring(strings))
        archive.writestr("xl/worksheets/sheet1.xml", ET.tostring(root))
    return data.getvalue()


def check_fixture():
    issue, start, url = cli.report(SAMPLE["page"])
    assert start == 2026 and "2026-27" in url
    rows = cli.parse(cli.sheet(workbook()), issue, start)
    assert len(rows) == 35 and rows[-1]["region"] == "Australia"
    assert rows[-1]["month"] == "2026-11" and rows[-1]["ytd_million_litres"] == 3300


if __name__ == "__main__":
    check_fixture()
    live = cli.request([])
    if "error" in live and live["error"]["code"] in (4, 5):
        print("[SKIP]", live["error"]["message"])
    else:
        assert "error" not in live, live.get("error")
        m = live["meta"]
        assert m["returned"] == 7 and m["total"] % 7 == 0
        assert all(r["month"] == m["latest_data"] for r in live["results"])
        print("[PASS] fixture and live", m["latest_data"], m["total"], "monthly rows")
