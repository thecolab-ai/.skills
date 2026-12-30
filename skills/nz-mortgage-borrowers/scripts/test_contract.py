#!/usr/bin/env python3
"""Exercise C31 workbook parsing without network access."""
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
TABLES = json.loads((ROOT / "tests/fixtures/c31.json").read_text())


def book(changes):
    source, info = TABLES
    cells = source.copy()
    # Fill just the intervening month headers between the two excerpted observations.
    start = cli.excel_date(cells["A6"])
    for row in range(7, 153):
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
                if v is None:
                    continue
                if v == "#N/A":
                    entries.append(f'<c r="{key}" t="e"><v>#N/A</v></c>')
                    continue
                if v is True:
                    entries.append(f'<c r="{key}" t="b"><v>1</v></c>')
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
    assert meta["latest_data"] == "2026-12-23" and meta["latest_month"] == meta["month"] == "2026-11"
    assert meta["paging_complete"] and meta["total"] == meta["returned"] == 19
    first = invoke("--borrower", "first-home")["results"]
    assert [(r["nzd_million"], r["committed_loans"]) for r in first] == [(1543, 2766), (830, 1332), (713, 1434)]
    for query, key in (("First–home", "first-home"), ("‘Fīrst home buyers’", "first-home"),
                       ("FHB", "first-home"), ("other owner‑occupiers", "other-owners"),
                       ("Investor", "investors"), ("Business purposes", "business"),
                       ("All borrower types", "total")):
        rows = invoke("--borrower", query)["results"]
        assert rows == [r for r in data["results"] if r["borrower"] == key]
    assert first[1]["amount_series"] == "LVRN.MMB1.BC1"
    assert first[1]["count_series"] == "LVRN.MMB2.BC1"
    bad = invoke("--borrower", "first-home", changes={"C153": True, "AB153": True})
    assert bad["meta"]["partial"] and bad["meta"]["missing_count"] == 2
    assert bad["meta"]["missing_cells"] == ["C153", "AB153"]
    assert bad["results"][0]["nzd_million"] is None and bad["results"][0]["committed_loans"] == 2766
    assert bad["results"][1]["committed_loans"] is None and bad["results"][2] == first[2]
    invoke(changes={"C4": True}, expected=6)
    assert invoke(changes={"B3": "#N/A"})["results"] == data["results"]
    invoke(changes={"C4": "#N/A"}, expected=6)
    error = invoke(changes={"W153": "#N/A"})
    assert error["meta"]["missing_cells"] == ["W153"]
    assert error["results"][1]["committed_loans"] is None
    partial = invoke("--borrower", "first-home", changes={"B153": None})
    assert partial["results"] == first and "B153" in partial["meta"]["notice"]
    partial = invoke(changes={"F153": None, "AB153": "..", "E153": None})
    assert partial["meta"]["partial"] and partial["results"][4]["nzd_million"] is None
    assert partial["results"][6]["committed_loans"] is None
    assert partial["results"][3] == data["results"][3]
    invoke("--borrower", "first-home", changes={c+"153": None for c in ("C","W","H","AB","M","AG")}, expected=6)
    investors = invoke("--borrower", "investors")["results"]
    assert len(investors) == 7 and investors[-1]["committed_loans"] == 1138
    assert investors[-1]["lvr"] == "Less than or equal to 60% LVR"
    assert (investors[-1]["amount_series"], investors[-1]["count_series"]) == ("LVRN.MMB1.TN", "LVRN.MMB2.TN")
    early = invoke("--month", "2014-08", "--borrower", "business")
    assert early["results"][0]["committed_loans"] == 477
    for month in ("2014-07", "2026-12", "2026-13", "unknown"):
        invoke("--month", month, expected=2)
    invoke("--borrower", "owner", expected=2)
    invoke("--page", "2", expected=2)
    invoke(year=2025, expected=6)
    assert "stale" in invoke(year=2027)["meta"]["notice"]
    for changes in ({"F4": "NZD"}, {"B5": "LVRN.MMB1.AN"}, {"AP5": "added"}, {"B2": "A1. Investors"},
                    {"A17": None}, {"A153": None}, {"Q153": "0"}):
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
