#!/usr/bin/env python3
"""Exercise the camera workbook reader and quarterly coverage without the network."""
import io
import json
import zipfile
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path
from unittest.mock import patch
from xml.sax.saxutils import escape

import cli
from smoke_test import SAMPLE, PAGE, TODAY, check_fixture
from contract_test import run_contract_test


def reduced():
    keep = [2, 4, 6, 357, 358, 359, 430, 431, 433, *range(435, 443)]
    dest = [2, 4, 6, 7, 8, 9, 10, 11, 13, *range(15, 23)]
    rows = {n: SAMPLE["rows"][str(source)].copy() for n, source in zip(dest, keep)}
    for dest, parts in ((7, [8, 9]), (13, [7, 10, 11])):
        for col in (1, 2):
            rows[dest][col] = str(sum(int(rows[n][col]) for n in parts))
    return rows


def workbook(rows):
    ns = cli.NS[1:-1]
    strings, sheet = [], []
    for n, row in rows.items():
        sheet.append(f'<row r="{n}">')
        for col, value in zip("BCD", row):
            if col == "B" or n == 6:
                sheet.append(f'<c r="{col}{n}" t="s"><v>{len(strings)}</v></c>')
                strings.append(f"<si><t>{escape(value)}</t></si>")
            else:
                sheet.append(f'<c r="{col}{n}"><v>{value}</v></c>')
        sheet.append("</row>")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        archive.writestr("xl/workbook.xml", f'<workbook xmlns="{ns}"><sheets><sheet/></sheets></workbook>')
        archive.writestr("xl/sharedStrings.xml", f'<sst xmlns="{ns}">{"".join(strings)}</sst>')
        archive.writestr("xl/worksheets/sheet1.xml", f'<worksheet xmlns="{ns}"><sheetData>{"".join(sheet)}</sheetData></worksheet>')
    return buf.getvalue()


def invoke(*args, page=PAGE, body=None, today=TODAY, error=None):
    if body is None:
        body = workbook(reduced())
    with patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=error), patch.object(
            cli.nzfetch, "fetch_bytes", return_value=(body, "application/octet-stream", "url")), patch.object(
            cli.time, "sleep"):
        return cli.read(args, today)


def check_filters():
    result = invoke("sites", "avalon road bridge", "--limit", "1")
    assert result["meta"]["partial"] and result["meta"]["matched"] == 2 and result["meta"]["returned"] == 1
    assert result["results"][0]["fines_aud"] == 208641
    result = invoke("systems", "mobile")
    assert result["results"][0]["infringements"] == 134746 and not result["results"][0]["site_breakdown"]
    assert result["meta"]["latest_data"] == "2026-03-31" and result["meta"]["site_rows"] == 2
    for args in (["sites", "Unknown"], ["systems", "Other"], ["sites"], ["sites", " "], ["systems", "--limit", "0"]):
        assert invoke(*args)["error"]["code"] == 2


def check_release():
    for page in ("", PAGE[:-8], PAGE.replace("Q3_Mar", "Q1_Mar"), PAGE.replace("Mar - 2026", "Mar - 2025"),
                 PAGE.replace('href="/sites', 'href="https://example.org/sites')):
        assert invoke("systems", page=page)["error"]["code"] == 6
    assert invoke("systems", today=date(2026, 3, 31))["error"]["code"] == 6
    assert "365 days" in invoke("systems", today=date(2027, 4, 1))["meta"]["note"]
    for n, col, value in ((6, 1, "New"), (4, 0, "Q4"), (8, 1, "1"), (9, 2, "-1"), (13, 2, "0"), (10, 0, "NEW")):
        rows = reduced()
        rows[n][col] = value
        assert invoke("systems", body=workbook(rows))["error"]["code"] == 6
    rows = reduced()
    del rows[9]
    for body in (b"", b"<html>", workbook(rows)):
        assert invoke("systems", body=body)["error"]["code"] == 6
    for error, code in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="30"), 4),
                        (cli.nzfetch.Blocked("challenge"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
        out = io.StringIO()
        with patch.object(cli.nzfetch, "fetch_text", side_effect=error), redirect_stdout(out):
            assert cli.main(["systems", "--json"]) == code
        data = json.loads(out.getvalue())
        assert not data["results"] and data["error"]["code"] == code
        if isinstance(error, cli.nzfetch.RateLimited):
            assert data["error"]["retry_after"] == "30"


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bay–Ōtaki") == cli.plain("Hawkes Bay-Otaki") == "hawkes bay otaki"
    check_fixture()
    check_filters()
    check_release()
    print("[PASS] quarter discovery, sites, system totals, dates and failures")
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
