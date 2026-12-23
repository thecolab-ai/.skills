#!/usr/bin/env python3
"""Offline verification with trimmed NSW Fair Trading worksheet cells."""
import io
import json
import zipfile
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

SKILL = Path(__file__).resolve().parents[1]
FIX = SKILL / "tests" / "fixtures"


def workbook(sheet, strings):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        archive.writestr("xl/sharedStrings.xml", strings)
        archive.writestr("xl/worksheets/sheet1.xml", sheet)
    return data.getvalue()


def invoke(*args):
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main(["rents", *args, "--json"])
    result = json.loads(out.getvalue())
    assert result["meta"]["retrieved_at"].endswith("Z") and result["meta"]["source_url"]
    assert code == result.get("error", {}).get("code", 0)
    if code:
        assert result["results"] == []
    return result


def fixtures():
    links = (FIX / "links.html").read_text()
    sheet = (FIX / "sheet.xml").read_text()
    strings = (FIX / "strings.xml").read_text()
    body = workbook(sheet, strings)
    # June 2026 ends in a visible row with height formatting but no cells.
    def append_rows(xml, last):
        return sheet.replace("A1:E9", f"A1:E{last}").replace("</sheetData>", xml + "</sheetData>")

    blank = '<row r="10" ht="16.5" customHeight="1" />'
    styled = '<row r="11" hidden="1"><c r="B11" s="2" /></row>'
    partial = '<row r="10"><c r="B10"><v>2000</v></c></row>'
    gap = sheet[:sheet.index('<row r="8"')] + '<row r="8" />' + sheet[sheet.index('<row r="9"'):]
    month = ("--month", "2026-11")
    assert cli.release(links, None, date(2026, 12, 12))[0] == "2026-11"
    for html, today in [(links, date(2027, 3, 5)), (links[:-20], date(2026, 12, 12)),
                        (links.replace("/sites", "https://example.invalid"), date(2026, 12, 12))]:
        try:
            cli.release(html, None, today)
        except ValueError:
            continue
        raise AssertionError("Invalid or stale source accepted")
    with patch.object(cli.nzfetch, "fetch_text", return_value=links), \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "", "")) as fetch:
        data = invoke("2000", *month, "--bedrooms", "0", "--dwelling", "f")
        assert data["meta"]["lodgements"] == 2 and data["meta"]["complete"]
        assert [r["weekly_rent_aud"] for r in data["results"]] == ["550", "700"]
        assert invoke("2880", *month)["results"][0]["weekly_rent_aud"] is None
        assert invoke("2880", *month)["results"][0]["lodgements"] == 3
        assert invoke("2166", *month)["results"][0]["dwelling"] == "Unlisted code"
        for args in [("0000",), ("2000", "--dwelling", "Z"), ("2000", "--bedrooms", "99"),
                     ("2000", "--month", "2010-03"), ("200",), ("2000", "--bogus")]:
            assert invoke(*month, *args)["error"]["code"] == 2
        for padded in (append_rows(blank, 10), append_rows(blank + styled, 11)):
            fetch.return_value = (workbook(padded, strings), "", "")
            result = invoke("2880", *month)
            assert "error" not in result, result.get("error")
            assert result["meta"]["workbook_rows"] == 6 and result["meta"]["lodgements"] == 3
        for bad in (body[:-70], workbook(sheet, strings.replace("Weekly Rent", "Bond")),
                    workbook(gap, strings), workbook(append_rows(partial + styled, 11), strings),
                    workbook(sheet.replace("46344", "46030"), strings),
                    workbook(sheet.replace('r="C4"', 'r="D4"'), strings),
                    workbook(sheet.replace("A1:E9", "A1:E10"), strings)):
            fetch.return_value = (bad, "", "")
            assert invoke("2000", *month)["error"]["code"] == 6
        for exception, code in [(cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                                (cli.nzfetch.RateLimited("429", retry_after="32"), 4)]:
            fetch.side_effect = exception
            error = invoke("2000", *month)["error"]
            assert error["code"] == code
        assert error["retry_after"] == "32"


if __name__ == "__main__":
    report = audit_skill(SKILL)
    fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
