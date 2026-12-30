#!/usr/bin/env python3
"""Offline spreadsheet, filter and transport failures."""
import io
import json
from pathlib import Path
from unittest.mock import patch
import xml.etree.ElementTree as ET
import zipfile
import zlib

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, fixtures

UID = cli.IDS["outer"]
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
            if key[0] in "BC":
                cell.set("t", "s")
                ET.SubElement(ET.SubElement(strings, "si"), "t").text = value
                value = str(len(strings)-1)
            ET.SubElement(cell, "v").text = value
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr("xl/workbook.xml", "<workbook><workbookPr/><sheets><sheet/></sheets></workbook>")
        archive.writestr("xl/sharedStrings.xml", ET.tostring(strings))
        archive.writestr("xl/worksheets/sheet1.xml", ET.tostring(table))
    return out.getvalue()


def check(code, *argv, change=None, failure=None, catalogue=cli.URL, final=LINK, skipped=0, **edits):
    body = book(change)
    record = dict(url=LINK, id=UID, format="XLSX", size=len(body), last_modified="2025-01-19T10:00:00")
    record.update(edits)
    package = {"success": True, "result": {"resources": [record]}}
    replies = [(json.dumps(package).encode(), "", catalogue), failure or (body, "", final)]
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies):
        data = cli.lookup(["outer", *argv])
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    else:
        assert "error" not in data, data.get("error")
        meta = data["meta"]
        assert meta["total"] == 3 - skipped and meta["source_url"] == LINK
        assert meta.get("skipped", 0) == skipped
        if skipped:
            assert meta["partial"] and len(meta["skipped_records"]) == skipped
            assert "139" in meta["warning"]
    return data["results"]


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("Türkiye") == "turkiye" and not cli.plain(" ’ ")
    for term in ("Dions", "Dion’s", "U Go"):
        assert check(0, "--operator", term, change={"C137": "U-Go (Dion's)"})[0]["cell"] == "O137"
    check(2, "--operator", "’")
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    fixtures()
    check(6, catalogue=cli.URL.split("?")[0])
    check(6, final=LINK + ".old")
    check(0, catalogue=cli.URL.replace("?", "/?"))
    row, = check(0, "--contract", "nisc001")
    assert row["cell"] == "O137" and row["on_time_percent"] == 97.7 and row["footnote"].startswith("*")
    first, second = check(0, "--month", "2024-06", "--operator", "Busways")
    assert first["on_time_percent"] == 96.3 and second["on_time_percent"] is None
    assert check(0, "--month", "2024-08", "--contract", "OSMBSC006")[0]["on_time_percent"] is None
    check(2, "--contract", "missing")
    check(2, "--month", "2023-12")
    check(2, "--month", "")
    check(6, size=1)
    with patch.object(zipfile.ZipFile, "read", side_effect=zlib.error("invalid block type")):
        check(6)
    check(6, url="https://example.invalid/report.xlsx")
    for change in ({"C132": "Changed"}, {"D132": None}, {"E132": "45678"}, {"B184": None}):
        check(6, change=change)
    for value in ("NaN", "1.1", "unknown"):
        bad = {"J139": value}
        assert len(check(0, change=bad)) == 3
        good = check(0, "--month", "2024-07", change=bad, skipped=1)
        assert [r["cell"] for r in good] == ["J137", "J138"]
        check(6, "--month", "2024-07", "--contract", "OMBSC006", change=bad)
    assert len(check(0, change={"C139": None}, skipped=1)) == 2
    assert len(check(0, change={"B139": "?"}, skipped=1)) == 2
    assert check(0, change={"B139": "OSMBSC006"}, skipped=2)[0]["contract"] == "*NISC001"
    # The optional star cannot turn two records for one contract into distinct contracts.
    assert check(0, change={"B139": "NISC001"}, skipped=2)[0]["contract"] == "OSMBSC006"
    check(6, "--contract", "*NISC001", change={"B139": "NISC001"})
    assert check(0, change={"B139": "OSMBSC006", "C139": None}, skipped=2)[0]["contract"] == "*NISC001"
    # An unreadable month does not invalidate good cells in other months.
    lost = {"J137": "bad", "J138": "bad", "J139": "bad"}
    assert len(check(0, change=lost)) == 3
    check(6, "--month", "2024-07", change=lost)
    # First annual block in the common layout, before the 2024 fixture.
    dates = {col + "118": str((cli.date(2023, i, 1) - cli.date(1899, 12, 30)).days)
             for i, col in enumerate("DEFGHIJKLMNO", 1)}
    earlier = [("118", {"B118": "Contract", "C118": "Operator", **dates}),
               ("119", {"B119": "OMBSC001", "C119": "Rover Motors", "D119": "0.975"})]
    args = cli.argparse.Namespace(area="outer", month="2023-01", operator=None, contract=None)
    row, = cli.parse(earlier + [(n, dict(pairs)) for n, pairs in SAMPLE], args, "2024-12", {})["results"]
    assert row["cell"] == "D119" and row["on_time_percent"] == 97.5
    check(4, failure=cli.nzfetch.Blocked("403"))
    check(5, failure=cli.nzfetch.FetchError("timeout"))
    assert not check(4, failure=cli.nzfetch.RateLimited("429", retry_after="12"))
    print(json.dumps(audit))
