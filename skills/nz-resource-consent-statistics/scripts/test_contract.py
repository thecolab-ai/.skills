#!/usr/bin/env python3
"""Exercise the Ministry worksheet parser and CLI without network access."""
import io
import json
import zipfile
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from xml.sax.saxutils import escape

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = '<a href="/assets/NMS-complete-dataset-2024-25.xlsx">2024/25 complete dataset (Excel, 23MB)</a></html>'
URL = cli.release(PAGE)[0]


def workbook(change=None):
    sample = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
    strings = []
    if change:
        change(sample)

    def row(number, values):
        cells = []
        for col, value in zip(sample["columns"], values):
            strings.append(value)
            cells.append(f'<c r="{col}{number}" t="s"><v>{len(strings)-1}</v></c>')
        return f'<row r="{number}">' + "".join(cells) + "</row>"

    start = f'<worksheet xmlns="{cli.NS[1:-1]}">'
    intro = start + row(1, [sample["introduction"]]) + "</worksheet>"
    # Simulate one additional council row with a blank statutory timeframe.
    raw = start + '<dimension ref="A1:DX7"/><sheetData>' + row(1, [sample["heading"]])
    raw += row(5, sample["headers"]) + row(6, sample["row"])
    raw += row(7, sample["row"][:-1] + [""]) + "</sheetData></worksheet>"
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr("xl/sharedStrings.xml", "<sst>" + "".join(
            f"<si><t>{escape(s)}</t></si>" for s in strings) + "</sst>")
        archive.writestr("xl/worksheets/sheet1.xml", intro)
        archive.writestr("xl/worksheets/sheet7.xml", raw)
    return output.getvalue()


def invoke(*args, body=None, page=PAGE, failure=None, code=0, today=cli.date(2026, 12, 23)):
    out = io.StringIO()
    with redirect_stdout(out), patch.object(cli, "datetime", wraps=cli.datetime) as clock, \
            patch.object(cli, "COUNCILS", 1), patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure), \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(body or workbook(), "", URL)):
        clock.now.return_value = datetime.combine(today, datetime.min.time())
        actual = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert actual == code, data
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def checks():
    result = invoke("--council", "Ashburton")
    assert result["meta"]["source_records"] == 2 and result["meta"]["latest_data"] == "2026-04-28"
    row, = result["results"]
    assert row["records"] == 2 and row["within_statutory_timeframe"] == {"Yes": 1, "Unknown": 1}
    assert row["decision"] == {"Granted": 2}
    invoke("--council", "Wrong", code=2)
    invoke(page="", code=6)
    invoke(page=PAGE + PAGE, code=6)
    invoke(body=workbook()[:-32], code=6)
    for change in (lambda s: s["headers"].reverse(), lambda s: s["row"].pop(),
                   lambda s: s["row"].__setitem__(0, "2023/24"), lambda s: s["row"].__setitem__(-1, "0")):
        invoke(body=workbook(change), code=6)
    invoke(today=cli.date(2028, 1, 1), code=6)
    invoke(failure=cli.nzfetch.Blocked("403"), code=4)
    invoke(failure=cli.nzfetch.FetchError("unavailable"), code=5)
    limited = invoke(failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="50"), code=4)
    assert limited["error"]["retry_after"] == "50"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
