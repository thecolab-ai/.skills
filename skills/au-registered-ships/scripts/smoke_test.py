#!/usr/bin/env python3
"""Exercise workbook parsing and check one live export."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
import zipfile
from xml.etree import ElementTree as ET
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
BLOCK = (ROOT / "tests/fixtures/export.json").read_text(encoding="utf-8")


def invoke(*args):
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"].get("index_url", data["meta"]["source_url"]) == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


PAGE = ('<html>Download the complete <a href="/sites/default/files/copy-of-list-of-registered-ships-'
        '21.12.2026.xlsx">list of registered ships</a><div>Last updated: 7 December 2026</div>'
        '<th>Length (metres)</th></html>')


def workbook(raw=BLOCK, bounds=None):
    rows = json.loads(raw)
    ref = f"A1:H{len(rows)}"
    table = ET.Element("table", ref=bounds or ref)
    headers = ET.SubElement(table, "tableColumns")
    for name in rows[0].values():
        ET.SubElement(headers, "tableColumn", name=name)
    strings = ET.Element("sst")
    root = ET.Element("worksheet")
    ET.SubElement(root, "dimension", ref=ref)
    data = ET.SubElement(root, "sheetData")
    for i, record in enumerate(rows, 1):
        row = ET.SubElement(data, "row", r=str(i))
        for col, value in record.items():
            cell = ET.SubElement(row, "c", r=f"{col}{i}")
            if value is None:
                continue
            if i == 1 or col not in "DE":
                cell.set("t", "s")
                ET.SubElement(cell, "v").text = str(len(strings))
                ET.SubElement(ET.SubElement(strings, "si"), "t").text = value
            else:
                ET.SubElement(cell, "v").text = value
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr("xl/workbook.xml", '<workbook><sheets><sheet name="Export"/></sheets></workbook>')
        archive.writestr("xl/tables/table1.xml", ET.tostring(table))
        archive.writestr("xl/sharedStrings.xml", ET.tostring(strings))
        archive.writestr("xl/worksheets/sheet1.xml", ET.tostring(root))
    return out.getvalue()


def fixture(code, *args, page=PAGE, blob=None, redirect=None):
    with (patch.object(cli.time, "sleep") as pause,
          patch.object(cli, "fetch_text", return_value=page),
          patch.object(cli.nzfetch, "fetch_bytes", side_effect=lambda url, **kw: (
              workbook() if blob is None else blob, "application/octet-stream", redirect or url)),
          patch.object(cli, "datetime", wraps=datetime) as clock):
        clock.now.return_value = datetime(2026, 12, 23)
        actual, data = invoke(*args)
        assert actual == code, data
        if code == 0:
            pause.assert_called_once_with(10)
    return data


def fixtures():
    data = fixture(0)
    assert data["meta"]["latest_data"] == "2026-12-21" and data["meta"]["index_updated"] == "2026-12-07"
    assert data["meta"]["workbook_rows"] == 7 and data["meta"]["paging_complete"]
    rows = data["results"]
    assert rows[0]["completion_year"] is rows[2]["completion_year"] is None
    assert rows[1]["registration_status"] == "Provisional" and rows[1]["imo_number"] is None
    assert rows[5]["length_metres"] == 212.1 and rows[5]["completion_year"] == 2024
    assert fixture(0, "--official", "863879", "--imo", "9936587")["results"] == [rows[5]]
    with patch.object(cli, "PAGE_SIZE", 2):
        second = fixture(0, "--name", "spirit", "--home-port", "devonport", "--page", "2")
        assert second["results"] == rows[5:] and second["meta"]["next_page"] is None
        assert second["meta"]["total"] == 4 and not second["meta"]["paging_complete"]


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture cell references, missing values and filters")
    code, data = invoke()
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(code)
    else:
        meta = data["meta"]
        assert meta["workbook_rows"] == meta["total"] + meta["skipped_count"]
        if meta["workbook_rows"]:
            assert meta["total"] >= meta["returned"] > 0
        else:
            assert not data["results"] and "No ships listed" in meta["warning"]
        print("[PASS] live", meta["latest_data"], meta["total"], "ships, skipped", meta["skipped_count"])
