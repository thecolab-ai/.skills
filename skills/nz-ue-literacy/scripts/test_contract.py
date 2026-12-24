#!/usr/bin/env python3
"""Test NZQA sheet parsing and row conditions offline."""
import io
import json
import zipfile
from xml.sax.saxutils import escape
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
F = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
PAGE = F["page"]


def workbook(change=None):
    raw = io.BytesIO()
    strings, rows = [], []
    for i, record in enumerate(F["rows"], 1):
        parts = []
        for col, value in zip("ABCDEFG", record):
            pos = col + str(i)
            value = (change or {}).get(pos, value)
            if value is None:
                parts.append(f'<c r="{pos}"/>')
            elif isinstance(value, int):
                parts.append(f'<c r="{pos}"><v>{value}</v></c>')
            else:
                parts.append(f'<c r="{pos}" t="s"><v>{len(strings)}</v></c>')
                strings.append(f"<si><t>{escape(value)}</t></si>")
        rows.append(f'<row r="{i}">{"".join(parts)}</row>')
    with zipfile.ZipFile(raw, "w") as z:
        z.writestr("xl/workbook.xml", '<workbook><sheets><sheet name="From 22 June 2023"/></sheets></workbook>')
        z.writestr("xl/sharedStrings.xml", "<sst>" + "".join(strings) + "</sst>")
        z.writestr("xl/worksheets/sheet1.xml", '<worksheet><dimension ref="A1:G5"/><sheetData>'
                   + "".join(rows) + "</sheetData></worksheet>")
    return raw.getvalue()


def invoke(code, response, *args, book=None):
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch, redirect_stdout(io.StringIO()) as out:
        if isinstance(response, Exception):
            fetch.side_effect = response
        else:
            raw = workbook() if book is None else book
            fetch.side_effect = lambda url, **kw: (response.encode() if url == cli.URL else raw, "", url)
        result = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert result == code, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.URL
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def check_fixture():
    data = invoke(0, PAGE)
    assert data["meta"]["latest_data"] == "2026-05-18" and data["meta"]["list_from"] == "2023-06-22"
    art, religion, scholarship = data["results"]
    assert (art["standard"], art["reading"], art["writing"]) == ("91180", "N", "Y")
    assert religion["credits"] == 6 and "version 2" in religion["subject_reference"]
    assert scholarship["standard"] is None and scholarship["credits"] is None and "2023" in scholarship["title"]
    assert invoke(0, PAGE, "--standard", "90826")["results"] == [religion]
    assert invoke(0, PAGE, "--query", "scholarship")["results"] == [scholarship]


def main():
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    check_fixture()
    old = invoke(0, PAGE.replace("2026", "2024"))
    assert "over one year" in old["meta"]["warning"]
    invoke(2, PAGE, "--standard", "10000")
    invoke(2, PAGE, "--standard", "ABC")
    invoke(2, PAGE, "--query", "unknown")
    invoke(2, PAGE, "--page", "2")
    for bad in ("", PAGE[:-8], PAGE.replace(".xlsx", ".csv"), PAGE.replace("2026", "2999")):
        invoke(6, bad)
    invoke(6, PAGE, book=workbook()[:-40])
    for change in ({"F2": "Write"}, {"A4": 91180}, {"G3": None}, {"E4": "X"}, {"C5": "Scholarship"}):
        invoke(6, PAGE, book=workbook(change))
    invoke(4, cli.nzfetch.Blocked("403"))
    invoke(5, cli.nzfetch.FetchError("unavailable"))
    limited = invoke(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="120"))
    assert limited["error"]["retry_after"] == "120"
    print("[PASS] filters, integrity, date warning and unavailable responses")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
