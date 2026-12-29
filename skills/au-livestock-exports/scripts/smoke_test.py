#!/usr/bin/env python3
"""Check a trimmed workbook and probe the current report."""
import io
import json
from pathlib import Path
import zipfile
import xml.etree.ElementTree as ET

import cli

ROOT = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
SAMPLE = json.loads((ROOT / "source-sample.json").read_text(encoding="utf-8"))
SHEET = (ROOT / "sheet.xml").read_text(encoding="utf-8")


def workbook(sheet=SHEET, as_of="31 January 2021"):
    data = io.BytesIO()
    strings = ET.Element("sst")
    for value in SAMPLE["strings"]:
        value = value.replace("to 2026", "to 2021").replace("30 November 2026", as_of)
        ET.SubElement(ET.SubElement(strings, "si"), "t").text = value
    with zipfile.ZipFile(data, "w") as archive:
        archive.writestr("xl/sharedStrings.xml", ET.tostring(strings))
        archive.writestr("xl/worksheets/sheet1.xml", sheet)
    return data.getvalue()


def check_fixture():
    assert cli.download(SAMPLE["link"]).endswith("2021-2026.xlsx")
    table = cli.sheet(workbook())
    assert table[13][1:3] == ["Sydney", "Malaysia"] and table[13][6] == "142"
    assert table[14][4] == "Goats" and table[15][6] == "24"


if __name__ == "__main__":
    check_fixture()
    live = cli.request([])
    if "error" in live and live["error"]["code"] in (4, 5):
        print("[SKIP]", live["error"]["message"])
    else:
        assert "error" not in live, live.get("error")
        m = live["meta"]
        assert m["total"] and m["total_head"] > 0
        assert all(r["month"] == m["latest_data"][:7] for r in live["results"])
        print("[PASS] fixture and live", m["latest_data"], m["total"], "rows", m["total_head"], "head")
