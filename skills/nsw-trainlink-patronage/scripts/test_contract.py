#!/usr/bin/env python3
"""Offline spreadsheet, filter and transport failures."""
import io
import json
from pathlib import Path
from unittest.mock import patch
import xml.etree.ElementTree as ET
import zipfile

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, fixtures

UID = cli.UID
LINK = cli.BASE + "example.xlsx"


def book(change=None):
    strings = ET.Element("sst")
    table = ET.Element("sheetData")
    for i, (n, cells) in enumerate(SAMPLE.items(), 1):
        row = ET.SubElement(table, "row", r=str(i))
        for key, raw in cells.items():
            value = (change or {}).get(key, raw)
            if value is None:
                continue
            col = key[:-len(n)]
            cell = ET.SubElement(row, "c", r=col+str(i))
            if i <= 2 or col in ("A", "B", "C") or value == "0-10":
                cell.set("t", "s")
                ET.SubElement(ET.SubElement(strings, "si"), "t").text = value
                value = str(len(strings)-1)
            ET.SubElement(cell, "v").text = value
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr("xl/workbook.xml", '<workbook xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                         '<sheets><sheet name="Passenger Journeys" r:id="rId1"/></sheets></workbook>')
        archive.writestr("xl/_rels/workbook.xml.rels", '<rels><rel Id="rId1" Target="worksheets/sheet1.xml"/></rels>')
        archive.writestr("xl/sharedStrings.xml", ET.tostring(strings))
        archive.writestr("xl/worksheets/sheet1.xml", ET.tostring(table))
    return out.getvalue()


def check(code, *argv, change=None, failure=None, **edits):
    body = book(change)
    record = dict(url=LINK, id=UID, format="XLSX", size=len(body), last_modified="2025-01-19T10:00:00")
    record.update(edits)
    package = {"success": True, "result": {"resources": [record]}}
    with patch.object(cli.nzfetch, "fetch_json", return_value=package), patch.object(
            cli.nzfetch, "fetch_bytes", return_value=(body, {}, LINK), side_effect=failure):
        data = cli.lookup(argv)
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    else:
        assert data["meta"]["total"] == 4 and data["meta"]["source_url"] == LINK
    return data["results"]


if __name__ == "__main__":
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    fixtures()
    trip = ("--service", "st21")
    row, = check(0, *trip)
    assert row["estimated_trips"] == 6779 and row["mode"] == "Train"
    assert check(0, *trip, "--month", "2021-07")[0]["estimated_trips"] == 446
    assert check(0, "--service", "121")[0]["trip_label"] is None
    assert check(0, "--service", "330")[0]["trip_label"] == "0-10"
    row, = check(0, "--text", "tenterfield")
    assert row["estimated_trips"] == 422 and row["mode"] == "Coach"
    check(2, "--service", "absent")
    check(2, *trip, "--month", "2026-12")
    check(2, *trip, "--month", "")
    check(6, *trip, size=1)
    check(6, *trip, url="https://example.invalid/report.xlsx")
    for change in ({"C2": "Changed"}, {"BP2": None}, {"BL1": "2027/28"}, {"BP23": "-1"},
                   {"BP78": "missing"}, {"B75": "330"}, {"B307": None}, {"A33": None}):
        check(6, *trip, change=change)
    check(4, *trip, failure=cli.nzfetch.Blocked("403"))
    check(5, *trip, failure=cli.nzfetch.FetchError("timeout"))
    check(4, *trip, failure=cli.nzfetch.RateLimited("429", retry_after="12"))
    print(json.dumps(audit))
