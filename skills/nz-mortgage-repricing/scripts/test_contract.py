#!/usr/bin/env python3
"""Exercise S33 workbook parsing without network access."""
import calendar
from xml.sax.saxutils import escape
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, date
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
TABLES = json.loads((ROOT / "tests/fixtures/s33.json").read_text())


def book(changes, long_run=False):
    source, info = TABLES
    cells = source.copy()
    if long_run:
        info = dict(info, B2="Banks: Assets - Floating and fixed loans fully secured by residential mortgage - S33")
        cells = {key: value for key, value in source.items() if key[0] in "ABCD" and key[1:] in ("1", "4", "5")}
        cells.update(B2="Total", C2="Floating", D2="Fixed", B6="99476", C6="23969", D6="75508",
                     A6=str((date(2004, 12, 31) - date(1899, 12, 30)).days), A269=source["A125"])
    # Fill just the intervening month headers between the excerpted observations.
    start = cli.excel_date(cells["A6"])
    for row in range(7, max(int(k[1:]) for k in cells if k[0] == "A" and k[1:].isdigit())):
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
                if isinstance(v, tuple):
                    kind, raw = v
                    entries.append(f'<c r="{key}" t="{kind}"><v>{raw}</v></c>')
                    continue
                if v == "#N/A":
                    entries.append(f'<c r="{key}" t="e"><v>#N/A</v></c>')
                    continue
                try:
                    float(v)
                except ValueError:
                    entries.append(f'<c r="{key}" t="s"><v>{len(strings)}</v></c>')
                    strings.append(f"<si><t>{escape(v)}</t></si>")
                else:
                    entries.append(f'<c r="{key}"><v>{v}</v></c>')
            archive.writestr(f"xl/worksheets/sheet{n}.xml", "<worksheet><sheetData><row>" + "".join(entries)
                             + "</row></sheetData></worksheet>")
        archive.writestr("xl/sharedStrings.xml", "<sst>" + "".join(strings) + "</sst>")
    return buffer.getvalue()


def invoke(*args, expected=0, changes=None, body=None, final=cli.WORKBOOK, failure=None, year=2026):
    out = io.StringIO()
    if body is None:
        body = book(changes or {})
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "", final), side_effect=failure) as fetch:
        clock.now.return_value = datetime(year, 12, 24, tzinfo=cli.NZ)
        code = cli.main([*args, "--json"])
        if not code:
            assert fetch.call_args.args[0] == final.split("?")[0]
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
    assert meta["paging_complete"] and meta["total"] == meta["returned"] == 36 and not meta["partial"]
    assert [r["balance_nzd_million"] for r in data["results"][:3]] == [408748, 38464, 370284]
    owner = invoke("--group", "owner-occupiers")["results"]
    for key, (title, *_) in cli.GROUPS.items():
        copied = invoke("--group", title + " ($m)")
        assert copied["results"] == [r for r in data["results"] if r["group"] == key]
    invoke("--group", "Unknown ($m)", expected=2)
    invoke("--group", "Owner occupier property use (%)", expected=2)
    for label in ("“Ōwner–occupiers”", "owner occupier", "Owner occupier property use"):
        assert invoke("--group", label)["results"] == owner
    for label in ("investor", "Residential investor", "Residential investor property use"):
        assert invoke("--group", label)["results"] == data["results"][14:25]
    invoke("--group", "‘’", expected=2)
    assert owner[3]["balance_nzd_million"] == 39449 and owner[3]["time_to_repricing"] == "=>1 day and <=3 months"
    assert owner[2]["time_to_repricing"] is None and owner[2]["balance_nzd_million"] == 270263
    assert invoke("--group", "business")["results"][-1]["balance_nzd_million"] == 0
    early = invoke("--group", "investors", "--month", "2016-12")["results"]
    assert len(early) == 11 and early[0]["balance_nzd_million"] == 66467
    assert early[5]["time_to_repricing"] == ">6 months and <=1 year" and early[5]["balance_nzd_million"] == 14393
    assert invoke(changes={"B6": "#N/A"})["results"] == data["results"]
    early = invoke("--month", "2016-12", changes={"B6": "#N/A"})
    assert early["meta"]["missing_count"] == 1 and early["results"][0]["balance_nzd_million"] is None
    invoke(changes={"B5": "#N/A"}, expected=6)
    for value in (None, "-1", "unknown", "#N/A"):
        part = invoke(changes={"H125": value})
        assert part["meta"]["partial"] and part["meta"]["missing_series"] == ["BSRA.MAM5A4.M3"]
        assert part["results"][6]["balance_nzd_million"] is None
        assert part["results"][7]["balance_nzd_million"] == 46989
    long_url = cli.WORKBOOK.replace("hs33.xlsx", "hs33-long-run.xlsx")
    for flags in ([], ["--group", "total"]):
        long = invoke("--month", "2004-12", *flags, body=book({}, True), final=long_url)
        assert long["meta"]["workbook_url"] == long_url and long["meta"]["total"] == 3
        assert "estimates" in long["meta"]["notice"] and long["meta"]["month"] == "2004-12"
        assert [r["balance_nzd_million"] for r in long["results"]] == [99476, 23969, 75508]
        assert [r["series"] for r in long["results"]] == [r["series"] for r in data["results"][:3]]
    for changes in ({"C5": "other"}, {"C2": "Fixed"}, {"D4": "%"}, {"A9": None}, {"E5": "extra"}):
        invoke("--month", "2004-12", body=book(changes, True), final=long_url, expected=6)
    invoke("--month", "2004-12", final=long_url, expected=6)
    invoke("--month", "2004-12", body=book({}, True), expected=6)
    assert "Property use" in invoke("--month", "2016-11", "--group", "investors", expected=2)["error"]["message"]
    for month in ("2004-11", "2026-12", "2026-13", "unknown"):
        invoke("--month", month, expected=2)
    invoke("--group", "unknown", expected=2)
    invoke("--page", "2", expected=2)
    invoke("--group", "total", changes={k+"125": None for k in "BCD"}, expected=6)
    invoke(year=2025, expected=6)
    assert "stale" in invoke(year=2027)["meta"]["notice"]
    for changes in ({"F4": "NZD"}, {"H5": "BSRA.MAM5A4.M6"}, {"AL5": "added"},
                    {"U2": "C2.3 >6 years"}, {"A17": None}, {"A125": None}, {"P1": "Other"}):
        invoke(changes=changes, expected=6)
    for cell in [("s", "99999"), ("b", "1")]:
        part = invoke(changes={"H125": cell})
        assert part["meta"]["partial"]
        assert part["meta"]["missing_count"] == 1 and part["meta"]["missing_series"] == ["BSRA.MAM5A4.M3"]
        assert part["results"] == [dict(row, balance_nzd_million=None) if row["series"] == "BSRA.MAM5A4.M3" else row
                                    for row in data["results"]]
    invoke(final=cli.WORKBOOK + "?view=other", expected=6)
    invoke(body=b"", expected=6)
    invoke(body=b"Service temporarily unavailable", expected=6)
    invoke(final=cli.WORKBOOK + "?page=2", expected=6)
    invoke(final=cli.SOURCE_URL, expected=6)
    invoke(final=cli.WORKBOOK.replace("www.rbnz.govt.nz", "other.invalid"), expected=6)
    assert invoke(final=cli.WORKBOOK + "?download=1")["results"] == data["results"]
    invoke(failure=cli.nzfetch.Blocked("blocked"), expected=4)
    invoke(failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert invoke(failure=limited, expected=4)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixture()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
