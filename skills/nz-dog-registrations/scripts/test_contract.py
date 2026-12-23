#!/usr/bin/env python3
"""Offline tests using trimmed Ministry raw rows in a minimal XLSX container."""
import io
import json
import zipfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
from xml.sax.saxutils import escape

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = '<a href="/assets/Uploads/Dog-control-statistics-Nov-2026.xlsx">'
URL = cli.workbook_url(PAGE)


def workbook(change=None):
    sample = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
    rows = [sample["header"], *sample["rows"]]
    if change:
        change(rows)
    strings = [sample["note"]]
    xml = [f'<worksheet xmlns="{cli.NS[1:-1]}"><dimension ref="A1:F{len(rows)}"/><sheetData>']
    for number, row in enumerate(rows, 1):
        xml.append(f'<row r="{number}">')
        for col, value in zip("ABCDEF", row):
            style = ""
            if isinstance(value, str):
                strings.append(value)
                value = len(strings) - 1
                style = ' t="s"'
            xml.append(f'<c r="{col}{number}"{style}><v>{value}</v></c>')
        xml.append("</row>")
    xml.append("</sheetData></worksheet>")
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as book:
        book.writestr("xl/sharedStrings.xml", "<sst>" + "".join(
            f"<si><t>{escape(s)}</t></si>" for s in strings) + "</sst>")
        book.writestr("xl/worksheets/sheet2.xml", "".join(xml))
    return buffer.getvalue()


def invoke(*args, code=0, body=None, failure=None, page=PAGE):
    output = io.StringIO()
    with patch.object(cli, "COUNCILS", 1), patch.object(cli, "GROUPS", 2), \
            patch.object(cli, "datetime") as clock, redirect_stdout(output), \
            patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure), \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(body or workbook(), "", URL)):
        clock.now.return_value.date.return_value = cli.date(2026, 12, 23)
        actual = cli.main([*args, "--json"])
    data = json.loads(output.getvalue())
    assert actual == code, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"]
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def checks():
    result = invoke("counts")
    assert result["meta"]["snapshot_nz"] == "2026-06-30"
    assert result["meta"]["total_rows"] == 2 and result["results"][0]["registered"] == 561105
    lab = invoke("counts", "--council", "Wellington", "--breed", "labrador")["results"]
    assert len(lab) == 1 and lab[0]["microchipped"] == 784 and lab[0]["dangerous"] == 0
    assert len(invoke("breeds", "--council", "New Zealand")["results"]) == 2
    assert cli.snapshot(2024).isoformat() == "2024-05-31"
    assert cli.snapshot(2025).isoformat() == "2025-06-30"
    for flag, value in [("--year", "2000"), ("--council", "Atlantis"), ("--breed", "Zeus"),
                        ("--breed", ""), ("--breed", "r")]:
        invoke("counts", flag, value, code=2)
    for change in (lambda r: r.pop(), lambda r: r.append(r[-1]), lambda r: r.clear(),
                   lambda r: r[0].reverse(), lambda r: r[-1].__setitem__(5, "<4"),
                   lambda r: [row.__setitem__(4, 2019) for row in r[1:]]):
        invoke("counts", body=workbook(change), code=6)
    invoke("counts", body=workbook()[:-40], code=6)
    invoke("counts", page=PAGE + PAGE, code=6)
    invoke("counts", failure=cli.nzfetch.Blocked("blocked"), code=4)
    invoke("counts", failure=cli.nzfetch.FetchError("unavailable"), code=5)
    limited = invoke("counts", failure=cli.nzfetch.RateLimited("429", retry_after="20"), code=4)
    assert limited["error"]["retry_after"] == "20"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
