#!/usr/bin/env python3
"""Exercise B25–B27 workbook parsing without network access."""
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


def book(product, changes):
    code = cli.PRODUCTS[product][0].lower()
    source, info = json.loads((ROOT / f"tests/fixtures/{code}.json").read_text())
    cells = source.copy()
    # Fill just the intervening month headers between the two excerpted observations.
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
        body = book(args[0] if args and args[0] in cli.PRODUCTS else "term", changes or {})

    def reply(url, **kwargs):
        return body, "", url if final_url is None else final_url

    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=failure or reply):
        clock.now.return_value = datetime(year, 12, 24, tzinfo=cli.NZ)
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"].startswith(cli.PAGE) and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_fixture():
    for product, total in (("savings", 4), ("term", 10), ("term-pie", 10)):
        partial = invoke(product, changes={"B124": None})
        meta = partial["meta"]
        assert meta["partial"] and meta["returned"] == total - 1 and meta["total"] == total
        assert meta["skipped"] == [invoke(product)["results"][0]["series"]]
        assert meta["skipped"][0] in meta["notice"]
    invoke("savings", changes={c + "124": None for c in "BCDE"}, expected=6)
    savings = invoke("savings")
    meta = savings["meta"]
    assert meta["latest_data"] == "2026-12-07" and meta["latest_month"] == meta["month"] == "2026-11"
    assert meta["paging_complete"] and meta["total"] == meta["returned"] == 4
    assert [r["rate_percent_pa"] for r in savings["results"]] == [2.11, 0.54, 1.27, 1.36]
    assert savings["results"][3]["product"] == "Cash PIE"
    june = invoke("savings", "--month", "2021-06", changes={
        "B59": "0.3", "C59": "7.0000000000000007E-2", "D59": "0.17", "E59": "0.21",
    })
    assert [r["rate_percent_pa"] for r in june["results"]] == [0.30, 0.07, 0.17, 0.21]
    for bad in ("1E", "7.1E-2", "1E+3", "1E-500", "NaN"):
        assert invoke("savings", changes={"C124": bad})["meta"]["skipped"] == ["INRD.MAD22"]
    term = invoke("term")
    pie = invoke("term-pie")
    assert len(term["results"]) == len(pie["results"]) == 10
    assert term["results"][4]["rate_percent_pa"] == 3.99
    assert term["results"][5]["rate_percent_pa"] == 4.23
    assert pie["results"][4]["rate_percent_pa"] == 4.03
    assert pie["results"][4]["product"] == "Term PIE"
    normalised = invoke("‘Tērm–PIE’", "--month", "2026–11", body=book("term-pie", {"B2": "1–mōnth"}))
    assert normalised["results"] == pie["results"] and normalised["meta"]["month"] == "2026-11"
    for product in ("term-pie", "savings"):
        for bad in (["--month", "2026-13"], ["--month"]):
            error = invoke(product, *bad, expected=2)
            assert error["meta"]["source_url"] == cli.PAGE + cli.PRODUCTS[product][1]
    invoke("term–", expected=2)
    invoke("term", changes={"B2": "−1 month"}, expected=6)
    invoke("term", changes={"A124": ("n", "46356</v><v>46355")}, expected=6)
    for cell in (("b", "1"), ("s", "999999"), ("n", "1</v><v>9")):
        bad_cell = invoke("savings", changes={"C124": cell})
        assert bad_cell["meta"]["skipped_count"] == 1 and bad_cell["meta"]["skipped"] == ["INRD.MAD22"]
        assert bad_cell["results"] == savings["results"][:1] + savings["results"][2:]
    early = invoke("term", "--month", "2017-01")
    assert early["results"][0]["rate_percent_pa"] == 1.38
    assert invoke("savings", changes={"C124": "0"})["results"][1]["rate_percent_pa"] == 0
    for month in ("2016-12", "2026-12", "2026-13", "unknown"):
        invoke("term", "--month", month, expected=2)
    invoke("term", "--page", "2", expected=2)
    invoke("unknown", expected=2)
    invoke("term", year=2025, expected=6)
    assert "stale" in invoke("term", year=2027)["meta"]["notice"]
    for changes in ({"F4": "NZD"}, {"B5": "INRD.MAD3"}, {"L5": "added"}, {"B2": "6 months"},
                    {"A17": None}, {"A124": None}):
        invoke("term", changes=changes, expected=6)
    for changes in ({"F124": None}, {"D124": "2.1234"}, {"C124": ".."}):
        assert invoke("term", changes=changes)["meta"]["returned"] == 9
    invoke("savings", changes={"E1": "Unconditional"}, expected=6)
    invoke("term-pie", body=book("term", {}), expected=6)
    invoke("term", body=b"", expected=6)
    invoke("term", changes={"B2": ("s", "999999")}, expected=6)
    broken = io.BytesIO()
    with cli.ZipFile(broken, "w") as archive:
        archive.writestr("xl/workbook.xml", '<?xml version="1.0" encoding="unknown-encoding"?><workbook/>')
    invoke("term", body=broken.getvalue(), expected=6)
    invoke("term", body="<title>Website unavailable - Reserve Bank of New Zealand - Te Pūtea Matua</title>".encode(), expected=6)
    invoke("term", final_url="https://www.rbnz.govt.nz/", expected=6)
    workbook = invoke("term")["meta"]["workbook_url"]
    invoke("term", final_url=workbook + "?download=1")
    invoke("term", final_url=workbook + "?page=2", expected=6)
    invoke("term", failure=cli.nzfetch.Blocked("blocked"), expected=4)
    invoke("term", failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert invoke("term", failure=limited, expected=4)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixture()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
