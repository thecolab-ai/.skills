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
LINK = cli.BASE + UID + "/download/example.xlsx"


def book(change=None):
    strings = ET.Element("sst")
    table = ET.Element("sheetData")
    for number, cells in SAMPLE:
        row = ET.SubElement(table, "row", r=number)
        for key, raw in cells:
            value = (change or {}).get(key, raw)
            if value is None:
                continue
            cell = ET.SubElement(row, "c", r=key)
            if number == "1" or key[0] in "HIJ":
                cell.set("t", "s")
                ET.SubElement(ET.SubElement(strings, "si"), "t").text = value
                value = str(len(strings)-1)
            ET.SubElement(cell, "v").text = value
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr("xl/workbook.xml", "<workbook><workbookPr/><sheets><sheet name='BusData'/></sheets></workbook>")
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
        data = cli.lookup(list(argv))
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
    gs, rom = check(0)
    assert gs["driver_vacancies"] == 157 and rom["worksheet_row"] == 84
    assert check(0, "--region", "ROM", "--all")[0]["complaints_per_100k_boardings"] == 30.7
    assert check(0, "--month", "2026-10")[0]["cancelled_percent"] == 1
    assert check(0, change={"C42": "0"})[0]["cancelled_percent"] == 0
    check(2, "--region", "unknown")
    check(2, "--month", "2026-12")
    check(2, "--month", "")
    check(2, "--month", "2026-11", "--all")
    check(6, size=1)
    check(6, url="https://example.invalid/report.xlsx")
    for change in ({"C1": "Changed"}, {"D42": None}, {"A42": "46296"}, {"E83": "NaN"},
                   {"C84": "1.1"}, {"F42": "-1"}, {"G41": "1"}, {"H84": "GS"}, {"G84": None}):
        check(6, change=change)
    check(4, failure=cli.nzfetch.Blocked("403"))
    check(5, failure=cli.nzfetch.FetchError("timeout"))
    check(4, failure=cli.nzfetch.RateLimited("429", retry_after="12"))
    print(json.dumps(audit))
