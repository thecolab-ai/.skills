#!/usr/bin/env python3
"""Exercise both contact formats with synthetic workbooks, offline."""
import io
import json
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import assert_empty_text, run_contract_test

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())


def workbook(kind, rows, end=None, modified=None):
    buf = io.BytesIO()
    strings, records = [], []
    for n, values in enumerate(rows, 1):
        cells = []
        for letter, value in zip("ABCDE", values):
            if isinstance(value, str):
                strings.append(f"<si><t>{value}</t></si>")
                cells.append(f'<c r="{letter}{n}" t="s"><v>{len(strings)-1}</v></c>')
            else:
                cells.append(f'<c r="{letter}{n}"><v>{value}</v></c>')
        records.append(f'<row r="{n}">{"".join(cells)}</row>')
    stamp = modified or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    ns = cli.NS[1:-1]
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("docProps/core.xml", f"<core><modified>{stamp}</modified></core>")
        z.writestr("xl/workbook.xml", f'<workbook xmlns="{ns}" xmlns:r="urn:rel"><sheets>'
                   f'<sheet name="{cli.LISTS[kind][1]}" r:id="a"/></sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels", '<rels><rel Id="a" Target="worksheets/sheet1.xml"/></rels>')
        z.writestr("xl/sharedStrings.xml", f'<sst xmlns="{ns}">{"".join(strings)}</sst>')
        z.writestr("xl/worksheets/sheet1.xml", f'<worksheet xmlns="{ns}"><dimension ref="A1:E{end or len(rows)}"/>'
                   f'<sheetData>{"".join(records)}</sheetData></worksheet>')
    return buf.getvalue()


def run(*args, kind="hospitals", rows=None, failure=None, paged=False, **kw):
    label = cli.LISTS[kind][0].replace("-", " ")
    link = (f'<a aria-label="Contact details for {label} File type: Excel. Size: 10 KB." '
            'href="/sites/default/files/2026-03/test.xlsx">Excel</a>')
    page = (link * (2 if paged else 1)) + "</html>"
    with patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure), patch.object(
            cli.nzfetch, "fetch_bytes", return_value=(workbook(kind, rows or SAMPLE[kind], **kw),)), patch.object(
            cli.time, "sleep"):
        return cli.lookup([kind, *args])


def checks():
    all_rows = run()
    assert len(all_rows["results"]) == all_rows["meta"]["total"] == 2
    filtered = run("--postcode", "3001", "--name", "clinic", "--suburb", "Example north")
    assert filtered["meta"]["returned"] == 1 and filtered["results"][0]["telephone"] == "1300 000 000"
    centre = run("--suburb", "example", kind="centres")["results"][0]
    assert centre["row"] == 2 and centre["postcode"] == "3000" and centre["telephone"] == "02 5550 0002"
    for flag, value in [("--postcode", "0000"), ("--name", "missing"), ("--suburb", " "), ("--postcode", "30")]:
        assert run(flag, value)["error"]["code"] == 2
    head, first, last = SAMPLE["hospitals"]
    empty = run("--name", "clinic", rows=[head])
    assert empty["results"] == [] and empty["meta"]["total"] == 0 and "error" not in empty
    with patch.object(cli, "lookup", return_value=empty):
        assert_empty_text(cli.main, [], "No facilities listed in this workbook")
    assert run(rows=[head], end=3)["error"]["code"] == 6
    for rows in ([[]], [head, first[:-1], last], [SAMPLE["centres"][0], first],
                 [head, last[:-1] + [""]], [head, first[:-1] + ["03"]]):
        assert run(rows=rows)["error"]["code"] == 6
    assert "366 days" in run(modified="2015-10-10T00:00:00Z")["meta"]["notice"]
    for changes in (dict(end=4), dict(paged=True), dict(modified="2099-10-10T00:00:00Z")):
        assert run(**changes)["error"]["code"] == 6
    assert run(failure=cli.nzfetch.Blocked("403"))["error"]["code"] == 4
    assert run(failure=cli.nzfetch.FetchError("timeout"))["error"]["code"] == 5
    assert run(failure=cli.nzfetch.RateLimited("429", retry_after="20"))["error"]["retry_after"] == "20"


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bay–Ōtaki") == cli.plain("Hawkes Bay-Otaki") == "hawkes bay otaki"
    checks()
    sys.exit(run_contract_test(ROOT))
