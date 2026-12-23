#!/usr/bin/env python3
"""Check split localities, workbook integrity and public download availability."""
from copy import deepcopy
from datetime import date
import io
import json
from pathlib import Path
from unittest.mock import patch
from xml.sax.saxutils import escape
import zipfile

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
PAGE, ROWS = SAMPLE["page"], SAMPLE["rows"]


def fixture(rows, extra=0):
    output = io.BytesIO()
    strings, data = [], []
    for pos, row in enumerate(rows, 1):
        cells = []
        for column, value in row.items():
            cells.append(f'<c r="{column}{pos}" t="s"><v>{len(strings)}</v></c>')
            strings.append(f"<si><t>{escape(value)}</t></si>")
        data.append(f'<row r="{pos}">{"".join(cells)}</row>')
    with zipfile.ZipFile(output, "w") as book:
        book.writestr("xl/workbook.xml", '<workbook><sheets><sheet name="Place_Names_Electronic"/></sheets></workbook>')
        book.writestr("xl/sharedStrings.xml", "<sst>" + "".join(strings) + "</sst>")
        book.writestr("xl/tables/table1.xml", f'<table ref="A3:K{len(rows) + extra}"/>')
        book.writestr("xl/worksheets/sheet1.xml", f'<worksheet><dimension ref="A1:K{len(rows)}"/><sheetData>'
                      + "".join(data) + "</sheetData></worksheet>")
    return output.getvalue()


def fixtures():
    def check(code, place="Melbourne", page=PAGE, body=None, today=date(2026, 12, 23)):
        body = fixture(ROWS) if body is None else body
        reply = body if isinstance(body, Exception) else (body, "application/zip", cli.URL)
        with patch.object(cli.nzfetch, "fetch_text", side_effect=[page]), \
                patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]):
            data = cli.lookup([place, "--json"], today)
        assert data.get("error", {}).get("code", 0) == code, data.get("error")
        return data

    result = check(0)
    assert result["meta"]["latest_data"] == "2026-10-29" and not result["meta"]["partial"]
    assert result["meta"]["total"] == 6 and len(result["results"]) == 4
    assert {r["district"] for r in result["results"]} == {"Melbourne", "Prahran"}
    assert check(0, "3004")["results"][-1]["elector_count"] == 1144
    assert [r["ward"] for r in check(0, "ABBOTSFORD")["results"]] == ["Boulevard", "Langridge"]
    assert check(0, today=date(2027, 4, 1))["meta"]["stale"]
    for term in ("", "300", "?", "Not a locality", "9999"):
        check(2, term)
    for pos, key, value in [(0, "A", "Other"), (1, "A", "Undated"), (2, "B", "Ward")]:
        rows = deepcopy(ROWS)
        rows[pos][key] = value
        check(6, body=fixture(rows))
    rows = deepcopy(ROWS)
    rows[-1]["K"] = "0"
    assert check(0, body=fixture(rows))["results"][-1]["elector_count"] == 0
    del rows[-1]["K"]
    subset = check(0, body=fixture(rows))
    assert subset["meta"]["partial"] and subset["meta"]["skipped_count"] == 1 and len(subset["results"]) == 3
    check(6, "Unknown", body=fixture(rows))
    assert check(0, body=fixture(ROWS + [ROWS[-1]]))["meta"]["skipped_count"] == 2
    for bad in (b"", b"Access denied", fixture(ROWS, extra=1), fixture(ROWS)[:-60]):
        check(6, body=bad)
    for bad in ("", PAGE[:-8], PAGE + '<a rel="next">', PAGE.replace("October", "November")):
        check(6, page=bad)
    check(4, page=cli.nzfetch.Blocked("403"))
    check(5, body=cli.nzfetch.FetchError("timeout"))
    assert check(4, body=cli.nzfetch.RateLimited("HTTP 429", retry_after="20"))["error"]["retry_after"] == "20"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture: split localities, dates, partial rows and download failures")
    data = cli.lookup(["3000"])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        raise SystemExit(0 if skip else 1)
    assert all(r["postcode"] == "3000" for r in data["results"]) and data["meta"]["paging_complete"]
    print("[PASS] live", data["meta"]["latest_data"], data["meta"]["returned"], "rows")
