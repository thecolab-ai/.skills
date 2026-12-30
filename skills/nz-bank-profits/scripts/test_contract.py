#!/usr/bin/env python3
"""Exercise S20 workbook parsing without network access."""
import calendar
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, date
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
TABLES = json.loads((ROOT / "tests/fixtures/s20.json").read_text())


def book(changes):
    source, info = TABLES
    cells = source.copy()
    # Fill just the intervening quarter headers between the excerpted observations.
    start = cli.excel_date(cells["A6"])
    for row in range(7, 147):
        y, m = divmod(start.month - 1 + 3 * (row - 6), 12)
        year, month = start.year + y, m + 1
        day = date(year, month, calendar.monthrange(year, month)[1])
        cells["A" + str(row)] = str((day - date(1899, 12, 30)).days)
    cells.update(changes)
    strings, buffer = [], io.BytesIO()
    with cli.ZipFile(buffer, "w") as archive:
        archive.writestr("xl/workbook.xml", '<workbook xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                         '<workbookPr/><sheets><sheet name="Data" r:id="rId3"/>'
                         '<sheet name="Table Description" r:id="rId4"/></sheets></workbook>')
        archive.writestr("xl/_rels/workbook.xml.rels", '<rels><rel Id="rId3" Target="worksheets/sheet1.xml"/>'
                         '<rel Id="rId4" Target="worksheets/sheet2.xml"/></rels>')
        for n, items in enumerate((cells, info), 1):
            entries = []
            for key, v in items.items():
                if v == "#N/A":
                    entries.append(f'<c r="{key}" t="e"><v>#N/A</v></c>')
                    continue
                if isinstance(v, tuple):
                    kind, value = v
                    entries.append(f'<c r="{key}" t="{kind}"><v>{value}</v></c>')
                    continue
                if v is None:
                    continue
                try:
                    float(v)
                except ValueError:
                    entries.append(f'<c r="{key}" t="s"><v>{len(strings)}</v></c>')
                    strings.append(f"<si><t>{v}</t></si>")
                else:
                    entries.append(f'<c r="{key}"><v>{v}</v></c>')
            archive.writestr(f"xl/worksheets/sheet{n}.xml", "<worksheet><sheetData><row>" + "".join(entries)
                             + "</row></sheetData></worksheet>")
        archive.writestr("xl/sharedStrings.xml", "<sst>" + "".join(strings) + "</sst>")
    return buffer.getvalue()


def invoke(*args, expected=0, changes=None, body=None, failure=None, year=2026, final_url=None):
    out = io.StringIO()
    if body is None:
        body = book(changes or {})

    def reply(url, **kwargs):
        return body, "", url if final_url is None else final_url

    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=failure or reply):
        clock.now.return_value = datetime(year, 12, 24, tzinfo=cli.NZ)
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] == cli.SOURCE_URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_fixture():
    data = invoke()
    meta = data["meta"]
    assert meta["latest_data"] == "2026-11-25" and meta["latest_quarter"] == meta["quarter"] == "2026-Q3"
    assert meta["paging_complete"] and meta["total"] == meta["returned"] == 25
    assert invoke("--group", "income")["results"][-1]["value"] == "1762"
    assert invoke("--group", "margin")["results"][-1] == dict(
        group="margin", series="ISSR.QAQC", measure="Net interest margin", value="2.18", unit="% annualised")
    assert invoke("--group", "other")["results"][-1]["unit"] == "%"
    assert invoke("--group", "banks")["results"][0]["value"] == "26"
    with patch.dict(TABLES[1], B2="Registered banks’ income statement and related ratios – S20"):
        normalised = invoke("--quarter", "2026–q3", "--group", "‘Rēturns’",
                            changes={"L2": "B2. Interest–earning assets"})
    assert normalised["results"] == data["results"][14:16] and normalised["meta"]["quarter"] == "2026-Q3"
    assert invoke("--group", "Net–interest margin")["results"] == data["results"][16:19]
    for label, key in (("Income statement ($m)", "income"), ("Balance sheet ($m)", "balance"),
                       ("Profit ratios (%)", "returns"), ("Net interest margin (%)", "margin"),
                       ("Other ratios (%)", "other"), ("Registered banks", "banks")):
        assert invoke("--group", label)["results"] == invoke("--group", key)["results"]
    for bad in ("other-", "Profit ratios ($m)", "Income statement (%)"):
        invoke("--group", bad, expected=2)
    for cell in (("b", "1"), ("s", "999999"), ("n", "1</v><v>9")):
        bad_cell = invoke("--group", "income", changes={"J147": cell})
        assert bad_cell["results"][-1]["value"] is None and bad_cell["results"][:-1] == data["results"][:8]
        assert bad_cell["meta"]["partial"] and bad_cell["meta"]["skipped_count"] == 1
        assert bad_cell["meta"]["skipped"] == ["ISS.QAQD3"]
        assert not invoke("--group", "margin", changes={"J147": cell})["meta"]["partial"]
        invoke("--group", "banks", changes={"Z147": cell}, expected=6)
    early = invoke("--quarter", "1991-Q2", "--group", "balance")
    assert early["results"][0]["value"] == "78903"
    loss = invoke("--quarter", "1992-Q4")
    assert loss["meta"]["quarter_end"] == "1992-12-31"
    assert loss["results"][8]["value"] == "-137" and loss["results"][15]["value"] == "-18.4"
    for q in ("1991-Q1", "2026-Q4", "2026-Q5", "unknown"):
        invoke("--quarter", q, expected=2)
    invoke("--group", "expenses", expected=2)
    invoke("--page", "2", expected=2)
    invoke(year=2025, expected=6)
    assert "stale" in invoke(year=2027)["meta"]["notice"]
    for changes in ({"F147": None}, {"Z147": "0"}, {"Q147": ".."}, {"F147": "#N/A"}):
        partial = invoke(changes=changes)
        assert "Unknown observations (1)" in partial["meta"]["notice"]
        assert any(r[k] is None for r in partial["results"] for k in ('value',))
    for changes in ({"F4": "NZD"}, {"B5": "ISS.QAQA2"}, {"AA5": "added"}, {"B2": "A1. Revenue"},
                    {"A17": None}, {"A147": None}):
        invoke(changes=changes, expected=6)
    invoke(body=b"", expected=6)
    invoke(changes={"B2": ("s", "999999")}, expected=6)
    broken = io.BytesIO()
    with cli.ZipFile(broken, "w") as archive:
        archive.writestr("xl/workbook.xml", '<?xml version="1.0" encoding="unknown-encoding"?><workbook/>')
    invoke(body=broken.getvalue(), expected=6)
    invoke(body="<title>Website unavailable - Reserve Bank of New Zealand - Te Pūtea Matua</title>".encode(), expected=6)
    invoke(final_url="https://www.rbnz.govt.nz/", expected=6)
    workbook = invoke()["meta"]["workbook_url"]
    invoke(final_url=workbook + "?download=1")
    invoke(final_url=workbook + "?page=2", expected=6)
    invoke(failure=cli.nzfetch.Blocked("blocked"), expected=4)
    invoke(failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert invoke(failure=limited, expected=4)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixture()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
