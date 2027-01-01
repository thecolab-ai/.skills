#!/usr/bin/env python3
"""Check GIDI spreadsheet columns, amounts and failures offline."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch
import xml.etree.ElementTree as ET
import zipfile

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = '<a href="/assets/EECA-Resources/Co-funding/GIDI-Projects-source-data.xlsx">GIDI Projects - source data</a></html>'


def workbook(change=None, stamp="2020-05-01T10:00:00Z", size="A1:I3", header_only=False):
    source = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
    if header_only:
        source = source[:1]
    sheet = ET.Element("worksheet")
    ET.SubElement(sheet, "dimension", ref=size)
    table = ET.Element("table", ref=size)
    columns = ET.SubElement(table, "tableColumns")
    for title in source[0]:
        ET.SubElement(columns, "tableColumn", name=title)
    data = ET.SubElement(sheet, "sheetData")
    strings = ET.Element("sst")
    for i, values in enumerate(source, 1):
        row = ET.SubElement(data, "row", r=str(i))
        for key, raw in zip("ABCDEFGHI", values, strict=True):
            ref = key+str(i)
            value = (change or {}).get(ref, raw)
            if value is None:
                continue
            cell = ET.SubElement(row, "c", r=ref)
            if i == 1 or key < "H":
                cell.set("t", "s")
                ET.SubElement(ET.SubElement(strings, "si"), "t").text = value
                value = str(len(strings)-1)
            ET.SubElement(cell, "v").text = value
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr("docProps/core.xml", f"<core><modified>{stamp}</modified></core>")
        archive.writestr("xl/workbook.xml", '<book><sheets><sheet name="GIDI Projects - Source Data"/></sheets></book>')
        archive.writestr("xl/tables/table1.xml", ET.tostring(table))
        archive.writestr("xl/worksheets/sheet1.xml", ET.tostring(sheet))
        archive.writestr("xl/sharedStrings.xml", ET.tostring(strings))
    return out.getvalue()


def check_fixtures():
    def run(args=(), code=0, *, skipped=None, page=PAGE, body=None):
        output = io.StringIO()
        with patch.object(cli, "fetch_text", side_effect=[page]), redirect_stdout(output), \
                patch.object(cli, "download", return_value=body or workbook()):
            actual = cli.main([*args, "--json"])
        data = json.loads(output.getvalue())
        assert actual == code, data
        info = data["meta"]
        assert info["source_url"].startswith(cli.BASE) and info["retrieved_at"].endswith("Z")
        if code:
            assert not data["results"] and data["error"]["code"] == code
            return data["error"]
        assert info["total"] == len(data["results"]) and info["listed"] == 2
        assert info["partial"] == bool(skipped) and info["paging_complete"] == (not skipped)
        if skipped:
            assert info["skipped_count"] == 1 and skipped in info["skipped"][0]
        assert info["latest_data"].startswith("2020") and "stale" in info["note"]
        return data["results"]

    a, b = run()
    assert a["approved_nzd"] == "43212.10" and a["estimated_annual_abatement_tonnes"] == 255
    assert b["workbook_row"] == 3 and b["progress"] == "Operational"
    assert run(["--recipient", "test", "--site", "Whaka’tane", "--fuel", "coal"]) == [b]
    assert run(["--project", "heat", "--progress", "Under–way"]) == [a]
    detail = workbook({"C2": "A factory", "F2": "Factory’s heat-pump"})
    row, = run(["--project", "factorys hēat pump"], body=detail)
    assert row["recipient_description"] == "A factory" and row["project_benefits"] == "Factory’s heat-pump"
    for key in ("--fuel", "--site", "--recipient", "--project", "--progress"):
        run([key, " "], 2)
        run([key, "unknown"], 2)
    # Same recipient, title and site with conflicting amounts and statuses.
    run(code=6, body=workbook({"E3": "Heat"}))
    for edit in ({"A2": None}, {"F2": "Heat \ufffd"}, {"B3": "pending"}, {"I3": "12.4"},
                 {"H2": "1.234"}, {"I3": None}):
        number = next(iter(edit))[1]
        assert run(body=workbook(edit), skipped="workbook row " + number) == ([a] if number == "3" else [b])
    run(code=6, body=workbook({"H1": "Amount paid"}))
    run(code=6, body=workbook({"I2": None, "I3": None}))
    error = run(["--fuel", "Coal"], 6, body=workbook({"I3": None}))
    assert "Skipped 1" in error["message"] and "Test Factory" in error["message"]
    with patch.object(cli, "fetch_text", return_value=PAGE), patch.object(
            cli, "download", return_value=workbook({"I3": None})), redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0
    assert "Partial, skipped 1" in out.getvalue() and "Benefits Example" in out.getvalue()
    run(code=6, body=workbook(stamp="2099-01-01T10:00:00Z"))
    run(code=6, body=workbook(size="A1:I1", header_only=True))
    run(code=6, body=workbook(size="A1:I4"))
    run(code=6, body=workbook()[:120])
    for page in ("", PAGE+PAGE, PAGE.replace("</html>", '<a rel="next">')):
        run(code=6, page=page)
    run(code=4, page=cli.nzfetch.Blocked("challenge"))
    run(code=5, page=cli.nzfetch.FetchError("timeout"))
    assert run(code=4, page=cli.nzfetch.RateLimited("HTTP 429", retry_after="25"))["retry_after"] == "25"

def check_redirects():
    url = cli.PAGE
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b'{}', "", url.rstrip("/"))):
        assert cli.download(url, allowed_hosts={cli.HOST}, timeout=15) == b'{}'
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b'{}', "", url + "/other")):
        error = cli.lookup([])["error"]
        assert error["code"] == 6 and "Redirect" in error["message"]


if __name__ == "__main__":
    check_redirects()
    report = audit_skill(ROOT)
    check_fixtures()
    report["checks"].append("gidi_projects")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
