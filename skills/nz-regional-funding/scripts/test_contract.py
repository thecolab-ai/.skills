#!/usr/bin/env python3
"""Check the monthly spreadsheet layout, funding columns and partial responses offline."""
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch
import xml.etree.ElementTree as ET
import zipfile

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = ('<a href="https://www.growregions.govt.nz/assets/funding-announcements/'
        'all-kanoa-managed-projects-updated-november-2026.xlsx">'
        'All Kānoa managed projects as of November 2026.</a></html>')


def workbook(change=None, size="A1:T8", hidden="0", epoch="0", empty=False):
    source = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
    sheet = ET.Element("worksheet")
    ET.SubElement(sheet, "dimension", ref=size)
    data = ET.SubElement(sheet, "sheetData")
    strings = ET.Element("sst")
    numbers = (1, 2, 3, 5, 6, 7, 8)
    if empty:
        numbers, source = numbers[:4], source[:4]
    for number, values in zip(numbers, source, strict=True):
        row = ET.SubElement(data, "row", r=str(number), hidden=hidden)
        for key, raw in zip("ABCDEFGHIJKLMNOPQRST", values):
            ref = key+str(number)
            value = (change or {}).get(ref, raw)
            if value == "omit":
                continue
            cell = ET.SubElement(row, "c", r=ref)
            if value is None:
                continue
            if number <= 5 or key in "ABCDEFPQRT":
                cell.set("t", "s")
                ET.SubElement(ET.SubElement(strings, "si"), "t").text = value
                value = str(len(strings)-1)
            ET.SubElement(cell, "v").text = value
    strings.attrib.update(count=str(len(strings)), uniqueCount=str(len(strings)))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr("xl/workbook.xml", f'<book><workbookPr date1904="{epoch}"/>'
                         '<sheets><sheet name="Web Data"/></sheets></book>')
        archive.writestr("xl/worksheets/sheet1.xml", ET.tostring(sheet))
        archive.writestr("xl/sharedStrings.xml", ET.tostring(strings))
    return out.getvalue()


def check_fixtures():
    def run(args=(), code=0, page=PAGE, body=None, size=25, index_url=cli.PAGE, file_url=None):
        def fetch(url, **kwargs):
            if url == cli.PAGE:
                if isinstance(page, Exception):
                    raise page
                return page.encode(), "text/html", index_url
            return workbook() if body is None else body, "", file_url or url

        output = io.StringIO()
        with patch.object(cli, "SIZE", size), patch.object(cli, "datetime", wraps=cli.datetime) as clock, \
                patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch), redirect_stdout(output):
            clock.now.return_value = datetime(2027, 3, 1)
            actual = cli.main([*args, "--json"])
        data = json.loads(output.getvalue())
        assert actual == code, data
        info = data["meta"]
        assert info["source_url"].startswith(cli.BASE) and info["retrieved_at"].endswith("Z")
        if code:
            assert not data["results"] and data["error"]["code"] == code
            return data["error"]
        assert info["returned"] == len(data["results"]) and info["listed"] == 3
        assert info["latest_data"] == "2026-11-30" and "Stale" in info["note"]
        return data

    result = run()
    assert result["meta"]["paging_complete"] and result["meta"]["total"] == 3
    a, b, c = result["results"]
    assert a["approved_date"] == "2025-02-26" and a["paid_nzd"] == "2000000.00"
    assert b["aggregate_approved_nzd"] == "793189.00" and b["approved_nzd"] is None
    assert b["approved_date"] is None and b["contract_nzd"] is None
    assert c["paid_nzd"] == "0.00" and c["approved_nzd"] == "323731.10"
    assert run(["--region", "Tairawhiti", "--fund", "growth", "--status", "complete"])["results"] == [b]
    assert run(["--search", "council"])["results"] == [a, c]
    last = run(["--page", "2"], size=2)
    assert last["results"] == [c] and not last["meta"]["paging_complete"]
    assert run(["--fund", "RIF", "--funding-type", "loan"])["results"] == [a]
    assert run(["--fund", "pgf", "--sector", "Fōrestr’y"])["results"] == [c]
    for alias, expected in (("PGF", [dict(b, fund="PGF pilot"), c]), ("RIF", [a, dict(b, fund="RIF pilot")])):
        assert run(["--fund", alias], body=workbook({"B7": alias + " pilot"}))["results"] == expected
    assert run(body=workbook({"O6": "12.00"}))["results"][0] == dict(a, total_jobs=12)
    assert run(["--funding-type", "grant"])["results"] == [b, c]
    assert run(["--sector", "Airports"])["results"] == [a]
    details = workbook({"J6": "120.50", "N6": "500", "O6": "0", "Q6": "Agency",
                        "R6": "Fund – A", "T6": "Project summary"})
    row = run(body=details)["results"][0]
    assert row["forecast_spend_nzd"] == "120.50" and row["aggregate_forecast_spend_nzd"] == "500.00"
    assert row["total_jobs"] == 0 and b["total_jobs"] is None and b["forecast_spend_nzd"] is None
    assert (row["lead_agency"], row["allocation"], row["project_description"]) == (
        "Agency", "Fund – A", "Project summary")
    for key in ("--region", "--fund", "--search", "--status", "--sector", "--funding-type"):
        run([key, " "], 2)
        run([key, "unknown"], 2)
    run(["--page", "0"], 2)
    run(["--page", "2"], 2)
    for edit in ({"A6": None}, {"K7": "omit"}, {"S6": "60000"}, {"H6": "1.234"},
                 {"I8": "NaN"}, {"O6": "1.5"}, {"J7": "bad"}, {"N8": "NaN"}):
        broken = int(next(iter(edit))[1:])
        partial = run(body=workbook(edit))
        assert partial["results"] == [r for r in (a, b, c) if r["workbook_row"] != broken]
        info = partial["meta"]
        assert info["partial"] and info["total"] == 2 and info["skipped_count"] == 1
        assert info["skipped"][0].startswith(f"row {broken}")
    assert run(body=workbook({"A6": None}))["meta"]["skipped"] == ["row 6 (Example airport)"]
    original = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())[4]
    duplicate = workbook({col + "8": value for col, value in zip("ABCDEFGHIJKLMNOPQRST", original)})
    assert run(body=duplicate)["meta"]["skipped"] == ["row 8 (Example airport)"]
    responses = [(PAGE.encode(), "", cli.PAGE), (workbook({"O6": "0", "J6": "125", "H7": "bad"}),
                                                 "", cli.source(PAGE)[0])]
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=responses), \
            patch.object(cli, "datetime", wraps=cli.datetime) as clock, \
            redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
        clock.now.return_value = datetime(2027, 3, 1)
        assert cli.main([]) == 0
    assert "Total jobs 0" in out.getvalue() and "forecast spend" in out.getvalue() and "125.00" in out.getvalue()
    assert "Skipped 1 row 7 (Example parent)" in err.getvalue()
    run(["--search", "airport"], 6, body=workbook({"H6": "bad"}))
    for edit in ({"H5": "Paid"}, {"A2": "System Date: 31 October 2026"},
                 {"A6": None, "A7": None, "A8": None}):
        run(code=6, body=workbook(edit))
    run(code=6, page=PAGE.replace("<a ", "<!--<a ").replace("</a>", "</a>-->"))
    run(code=6, index_url=cli.BASE + "/")
    run(code=6, file_url=cli.PAGE)
    for bad in (b"", workbook(empty=True, size="A1:T5"), workbook(empty=True),
                workbook(hidden="1"), workbook(epoch="1"), workbook(size="A1:T9"), workbook()[:120]):
        run(code=6, body=bad)
    for page in ("", PAGE+PAGE, PAGE.replace("November", "December")):
        run(code=6, page=page)
    run(code=4, page=cli.nzfetch.Blocked("challenge"))
    run(code=5, page=cli.nzfetch.FetchError("timeout"))
    assert run(code=4, page=cli.nzfetch.RateLimited("HTTP 429", retry_after="25"))["retry_after"] == "25"


if __name__ == "__main__":
    import nztime
    assert cli.nztime.NZ.utcoffset(cli.datetime(2027, 1, 1)).total_seconds() == 13 * 3600
    assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawkes Bay 2026-27") == "hawkes bay 2026 27"
    assert not cli.plain(" ’ ")
    report = audit_skill(ROOT)
    check_fixtures()
    report["checks"].append("regional_funding")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
