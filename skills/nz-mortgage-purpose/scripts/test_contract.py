#!/usr/bin/env python3
"""Exercise C33 workbook parsing without network access."""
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
TABLES = json.loads((ROOT / "tests/fixtures/c33.json").read_text())


def book(changes):
    source, info = TABLES
    cells = source.copy()
    # Fill just the intervening month headers between the excerpted observations.
    start = cli.excel_date(cells["A6"])
    for row in range(7, 124):
        y, m = divmod(start.month - 1 + row - 6, 12)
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
                if isinstance(v, tuple):
                    kind, raw = v
                    if kind == "text":
                        strings.append(f"<si><t>{raw}</t></si>")
                        kind, raw = "s", len(strings) - 1
                    entries.append(f'<c r="{key}" t="{kind}"><v>{raw}</v></c>')
                    continue
                if v == "#N/A":
                    entries.append(f'<c r="{key}" t="e"><v>#N/A</v></c>')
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
    # Excel may store a whole number as text. Use its value, never the string index.
    stored = invoke(changes={"B124": ("text", "123"), "C124": ("text", "0")})
    assert [r["nzd_million"] for r in stored["results"][:2]] == [123, 0]
    assert not stored["meta"]["partial"]
    for bad in (("s", "-1"), ("s", "9" * 5000), ("b", "1")):
        gap = invoke(changes={"B124": bad})
        assert gap["meta"]["missing_count"] == 1
    invoke(changes={"B5": ("s", "999999")}, expected=6)
    assert meta["latest_data"] == "2026-12-23" and meta["latest_month"] == meta["month"] == "2026-11"
    assert meta["paging_complete"] and meta["total"] == meta["returned"] == 15
    refinance = invoke("--purpose", "refinancing")["results"]
    assert [(r["nzd_million"], r["committed_loans"]) for r in refinance] == [(1671, 2593), (66, 94), (1605, 2499)]
    assert refinance[-1]["lvr"] == "Less than or equal to 80% LVR"
    assert invoke("--purpose", "purchases")["results"][0]["nzd_million"] == 4388
    early = invoke("--month", "2017-01", "--purpose", "top-ups")
    assert early["results"][0]["committed_loans"] == 11090
    zero = invoke("--month", "2022-01", "--purpose", "refinancing")["results"][1]
    assert zero["nzd_million"] == zero["committed_loans"] == 0

    for purpose, (label, _) in cli.PURPOSES.items():
        assert invoke("--purpose", label)["results"] == invoke("--purpose", purpose)["results"]
    assert invoke("--purpose", "“Tōp–ups”", "--month", "2017–01")["results"] == early["results"]
    assert invoke("--purpose", "change of lender")["results"] == refinance
    assert invoke("--purpose", "Other commitments")["results"] == invoke("--purpose", "other")["results"]
    invoke("--purpose", "bridging finance", expected=2)
    assert not meta["partial"] and meta["missing_series"] == [] and meta["missing_count"] == 0
    assert refinance[1]["nzd_million_series"] == "LVRN.MMB1.BZD"
    assert refinance[1]["committed_loans_series"] == "LVRN.MMB2.BZD"
    assert invoke("--purpose", "total")["results"][1]["committed_loans_series"] == "LVRN.MMB2.BA"
    for bad in (("s", "999999"), ("b", "1"), "9" * 5000):
        part = invoke("--purpose", "refinancing", changes={"Y124": bad, "F124": None})
        assert part["meta"]["partial"] and part["meta"]["missing_count"] == 1
        assert part["meta"]["missing_series"] == ["LVRN.MMB2.BZD"]
        assert part["results"][1]["committed_loans"] is None and part["results"][1]["nzd_million"] == 66
    invoke(changes={"D2": "A3. Property purchases (excluding builds)"}, expected=6)
    invoke("--purpose", "purchases", changes={c + "124": None for c in ("D", "I", "N", "S", "X", "AC")}, expected=6)
    invoke("--month", "2026 11", expected=2)

    for month in ("2016-12", "2026-12", "2026-13", "unknown"):
        invoke("--month", month, expected=2)
    invoke("--purpose", "owner", expected=2)
    invoke("--page", "2", expected=2)
    invoke(year=2025, expected=6)
    assert "stale" in invoke(year=2027)["meta"]["notice"]
    for changes in ({"F124": None}, {"Q124": "-1"}, {"AB124": ".."}, {"F124": "#N/A"}):
        partial = invoke(changes=changes)
        assert "Unknown observations (1)" in partial["meta"]["notice"]
        assert any(r[k] is None for r in partial["results"] for k in ('nzd_million', 'committed_loans'))
    for changes in ({"F4": "NZD"}, {"V5": "LVRN.MMB2.BZA"}, {"AF5": "added"}, {"B2": "A1. Investors"},
                    {"A17": None}, {"A124": None}):
        invoke(changes=changes, expected=6)
    invoke(body=b"", expected=6)
    broken = io.BytesIO()
    with cli.ZipFile(broken, "w") as archive:
        archive.writestr("xl/workbook.xml", '<?xml version="1.0" encoding="unknown-encoding"?><workbook/>')
    invoke(body=broken.getvalue(), expected=6)
    invoke(body="<title>Website unavailable - Reserve Bank of New Zealand - Te Pūtea Matua</title>".encode(), expected=6)
    invoke(final_url="https://www.rbnz.govt.nz/", expected=6)
    workbook = invoke()["meta"]["workbook_url"]
    invoke(final_url=workbook + "?download=1")
    invoke(failure=cli.nzfetch.Blocked("blocked"), expected=4)
    invoke(failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert invoke(failure=limited, expected=4)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixture()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
