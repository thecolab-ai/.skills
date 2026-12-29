#!/usr/bin/env python3
"""Replay YTD sector counts and check the live national summary."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET
import zipfile

import cli

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests/fixtures"
PAGE = (FIX / "summary.html").read_text(encoding="utf-8")


def workbook(change=None, fixture="source-sample.json"):
    sample = json.loads((FIX / fixture).read_text())
    axis = 16 if fixture == "december.json" else 17
    strings = sample["strings"]
    sheet = ET.Element("sheetData")
    for record in sample["rows"]:
        index = int(next(iter(record))[1:])
        row = ET.SubElement(sheet, "row", r=str(index))
        for ref, raw in record.items():
            kind = "s" if index < axis or ref.startswith("A") else "n"
            cell = ET.SubElement(row, "c", r=ref, t=kind)
            ET.SubElement(cell, "v").text = change.get(ref, raw) if change else raw
    shared = ET.Element("sst")
    for i in range(max(map(int, strings))+1):
        ET.SubElement(ET.SubElement(shared, "si"), "t").text = strings.get(str(i), "")
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr("xl/workbook.xml", '<workbook><sheets><sheet name="AEI_Pivot"/></sheets></workbook>')
        archive.writestr("xl/sharedStrings.xml", ET.tostring(shared))
        archive.writestr("xl/worksheets/sheet1.xml", b"<worksheet>" + ET.tostring(sheet) + b"</worksheet>")
    return out.getvalue()


def invoke(*args):
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"].startswith("https://" + cli.HOST + "/")
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def fixtures():
    def test(expected, *args, page=PAGE, cells=None, failure=None, now=datetime(2026, 12, 23),
             final=cli.URL, workbook_final=None):
        def download(url, **kwargs):
            if failure:
                raise failure
            if url == cli.URL:
                return page.encode(), "", final
            return workbook(cells), "", workbook_final or url

        with patch.object(cli, "datetime", wraps=datetime) as clock, \
                patch.object(cli.nzfetch, "fetch_bytes", side_effect=download) as fetch:
            clock.now.return_value = now
            code, data = invoke(*args)
            assert code == expected, data
            if not args:
                assert fetch.call_count == 1
            return data

    main = test(0)
    assert main["results"] == [dict(sector="Grand Total", students=738694, enrolments=866252, commencements=327270)]
    assert main["meta"]["latest_data"] == "2026-08" and main["meta"]["page_date"] == "2026-10-23"
    assert main["meta"]["warning"] and not main["meta"]["partial"]
    assert not test(0, now=datetime(2026, 10, 30))["meta"]["warning"]
    args = ("--sector", "all")
    test(6, final=cli.URL.rsplit("/", 1)[0])
    test(0, final=cli.URL + "/")
    test(6, *args, workbook_final=cli.URL)
    rows = test(0, *args)["results"]
    assert rows[-1] == main["results"][0] and rows[2]["commencements"] == 8008 and len(rows) == 6
    old = test(0, "--year", "2025", "--sector", "vet")
    assert old["meta"]["period_end"] == "2025-08"
    assert old["results"] == [dict(sector="VET", enrolments=315055, commencements=118721)]
    assert test(0, "--year", "2019")["results"] == [dict(sector="Grand Total", enrolments=841066, commencements=399197)]
    for year in ("", "2018", "2027", "Aug"):
        test(2, "--year", year)
    test(2, "--sector", "tafe")
    assert test(0, now=datetime(2027, 3, 25))["meta"]["warning"]
    test(6, now=datetime(2026, 9, 15))
    for page in ("", PAGE[:-10], PAGE.replace("<li>", "<li hidden>"), PAGE.replace("738,694", "888,999"),
                 PAGE.replace("August 2026", "July 2026", 1), PAGE + '<a rel="next">Next</a>'):
        test(6, page=page)
    test(6, *args, page=PAGE.replace("august-2026", "may-2026"))
    for cells in ({"B2": "1"}, {"B3": "8"}, {"B16": "82"}, {"I17": "2025"}, {"Q23": "300000"}, {"I20": "15000"}):
        test(6, *args, cells=cells)
    for cells in ({"I20": ""}, {"Q20": "N/A"}, {"I20": "15"}, {"I20": "-1"}, {"I20": "300.12"}):
        partial = test(0, *args, cells=cells)
        assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
        assert partial["results"] == rows[:2] + rows[3:]
        test(6, "--sector", "schools", cells=cells)
    assert test(0, *args, cells={"A20": "12"})["results"] == rows[:1] + rows[3:]
    test(4, failure=cli.nzfetch.Blocked("403"))
    test(5, failure=cli.nzfetch.FetchError("timeout"))
    assert test(4, failure=cli.nzfetch.RateLimited("429", retry_after="32"))["error"]["retry_after"] == "32"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture totals, dates, sectors, damaged counts and outages")
    code, data = invoke()
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(code)
    else:
        assert data["results"][0]["students"] > 0
        print("[PASS] national summary", data["meta"]["latest_data"])
