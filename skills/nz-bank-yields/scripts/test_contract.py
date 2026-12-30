#!/usr/bin/env python3
"""Exercise B6 and B7 workbook parsing without network access."""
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


def book(product, changes, cols="", extra=""):
    code = cli.PRODUCTS[product][0].lower()
    source, info = json.loads((ROOT / f"tests/fixtures/{code}.json").read_text())
    cells = source.copy()
    # Fill just the intervening month headers between the two excerpted observations.
    start = cli.excel_date(cells["A6"])
    for row in range(7, max(int(k[1:]) for k in cells if k.startswith("A"))):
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
                if v == "bad-reference":
                    entries.append(f'<c r="{key}" t="s"><v>99999</v></c>')
                    continue
                if v == "#N/A":
                    entries.append(f'<c r="{key}" t="e"><v>{v}</v></c>')
                    continue
                try:
                    float(v)
                except ValueError:
                    entries.append(f'<c r="{key}" t="s"><v>{len(strings)}</v></c>')
                    strings.append(f"<si><t>{v}</t></si>")
                else:
                    entries.append(f'<c r="{key}"><v>{v}</v></c>')
            if n == 1:
                entries.append(extra)
            archive.writestr(f"xl/worksheets/sheet{n}.xml", "<worksheet>" + (cols if n == 1 else "") + "<sheetData><row>" + "".join(entries)
                             + "</row></sheetData></worksheet>")
        archive.writestr("xl/sharedStrings.xml", "<sst>" + "".join(strings) + "</sst>")
    return buffer.getvalue()


def invoke(*args, expected=0, changes=None, body=None, failure=None, year=2026, final_url=None):
    out = io.StringIO()
    if body is None:
        body = book(args[0] if args and args[0] in cli.PRODUCTS else "deposits", changes or {})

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
    for extra in ('<c r="A123"/><c r="A123"><v>46326</v></c>',
                  '<c r="A123"><v>46326</v><v>46296</v></c>'):
        invoke("loans", body=book("loans", {"A123": None}, extra=extra), expected=6)

    pasted = invoke("“Lōans”", "--month", "2017–01", body=book("loans", {}))
    assert pasted["meta"]["product"] == "loans" and pasted["results"][2]["rate_percent_pa"] == 4.67
    duplicate = invoke("loans", body=book("loans", {}, extra='<c r="C123"><v>9</v></c>'))
    assert duplicate["meta"]["skipped_count"] == 1 and "INRY.MAA1451" in duplicate["meta"]["skipped"][0]
    assert [r["rate_percent_pa"] for r in duplicate["results"]] == [4.83, 4.8, 5.4]
    for extra in ('<c r="C123"/><c r="C123"><v>9</v></c>',
                  '<c r="C123"><v>9</v></c><c r="C123"/>',
                  '<c r="C123"><v>9</v><v>5</v></c>'):
        ambiguous = invoke("loans", body=book("loans", {"C123": None}, extra=extra))
        assert ambiguous["results"] == duplicate["results"]
        assert ambiguous["meta"]["skipped"] == duplicate["meta"]["skipped"]

    for product, latest, first in (
        ("loans", [4.83, 5.02, 4.80, 5.40], [4.76, 5.09, 4.67, 4.54]),
        ("deposits", [2.42, 1.44, 3.64], [2.11, 1.26, 3.29]),
    ):
        data = invoke(product)
        meta = data["meta"]
        assert meta["month"] == meta["latest_month"] == "2026-10" and meta["latest_data"] == "2026-12-07"
        assert meta["returned"] == meta["total"] == len(latest) and meta["paging_complete"] and not meta["partial"]
        assert [r["rate_percent_pa"] for r in data["results"]] == latest
        early = invoke(product, "--month", "2017-01")
        assert [r["rate_percent_pa"] for r in early["results"]] == first
        for bad in (None, "#N/A", "bad-reference", "NaN", "5.123", "1e9", ".."):
            partial = invoke(product, changes={"C123": bad})
            assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
            assert data["results"][1]["series"] in partial["meta"]["skipped"][0]
            assert partial["results"] == data["results"][:1] + data["results"][2:]
        cols = '<cols><col min="3" max="3" hidden="1"/></cols>'
        assert invoke(product, body=book(product, {}, cols))["meta"]["skipped_count"] == 1
        assert invoke(product, changes={"C123": "0"})["results"][1]["rate_percent_pa"] == 0
        invoke(product, year=2025, expected=6)
        assert "stale" in invoke(product, year=2027)["meta"]["notice"]
        for changes in ({"A123": None}, {"A17": None}, {"A7": "42766"}, {"C4": "bps"},
                        {"C1": "Other"}, {"C5": "other"}, {"B2": "unknown"}, {"F5": "new"},
                        {c+"123": None for c in "BCDE"}):
            invoke(product, changes=changes, expected=6)
        for month in ("2016-12", "2026-11", "2026-13", "unknown"):
            error = invoke(product, "--month", month, expected=2)
            assert error["meta"]["source_url"] == cli.PAGE + cli.PRODUCTS[product][1]
    invoke("loans", body=book("deposits", {}), expected=6)
    invoke("deposits", "--page", "2", expected=2)
    invoke("unknown", expected=2)
    invoke("loans", body=b"", expected=6)
    broken = io.BytesIO()
    with cli.ZipFile(broken, "w") as archive:
        archive.writestr("xl/workbook.xml", '<?xml version="1.0" encoding="unknown-encoding"?><workbook/>')
    invoke("loans", body=broken.getvalue(), expected=6)
    invoke("loans", body="<title>Website unavailable - Reserve Bank of New Zealand - Te Pūtea Matua</title>".encode(), expected=6)
    invoke("loans", final_url="https://www.rbnz.govt.nz/", expected=6)
    workbook = invoke("loans")["meta"]["workbook_url"]
    invoke("loans", final_url=workbook + "?download=1")
    invoke("loans", failure=cli.nzfetch.Blocked("blocked"), expected=4)
    invoke("loans", failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert invoke("loans", failure=limited, expected=4)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixture()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
