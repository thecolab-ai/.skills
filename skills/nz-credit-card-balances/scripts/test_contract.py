#!/usr/bin/env python3
"""Exercise C12 workbook parsing without network access."""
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
TABLES = json.loads((ROOT / "tests/fixtures/c12.json").read_text())


def book(basis, changes, cols="", extra="", hidden="", publisher=cli.PUBLISHER):
    source, info = TABLES[basis]
    info = dict(info, B1=publisher)
    cells = source.copy()
    # Fill just the intervening month headers between the two excerpted observations.
    start = cli.excel_date(cells["A6"])
    for row in range(7, 321 if basis == "daily-average" else 556):
        y, m = divmod(start.month - 1 + row - 6, 12)
        year, month = start.year + y, m + 1
        day = date(year, month, calendar.monthrange(year, month)[1])
        cells["A" + str(row)] = str((day - date(1899, 12, 30)).days)
    cells.update(changes)
    strings, buffer = [], io.BytesIO()
    with cli.ZipFile(buffer, "w") as archive:
        archive.writestr("xl/workbook.xml", '<workbook xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                         '<workbookPr/><sheets><sheet name="Data" r:id="rId3"'
                         + (' state="hidden"' if hidden == "sheet" else '') + '/>'
                         '<sheet name="Table Description" r:id="rId4"/></sheets></workbook>')
        archive.writestr("xl/_rels/workbook.xml.rels", '<rels><rel Id="rId3" Target="worksheets/sheet1.xml"/>'
                         '<rel Id="rId4" Target="worksheets/sheet2.xml"/></rels>')
        for n, items in enumerate((cells, info), 1):
            entries = []
            for key, v in items.items():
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
            if n == 1:
                entries.append(extra)
            row = '<row hidden="1">' if n == 1 and hidden == "row" else "<row>"
            archive.writestr(f"xl/worksheets/sheet{n}.xml", "<worksheet>" + (cols if n == 1 else "")
                             + "<sheetData>" + row + "".join(entries) + "</row></sheetData></worksheet>")
        archive.writestr("xl/sharedStrings.xml", "<sst>" + "".join(strings) + "</sst>")
    return buffer.getvalue()


def invoke(*args, expected=0, basis="month-end", changes=None, body=None, failure=None, year=2026, final_url=None):
    out = io.StringIO()
    if body is None:
        body = book(basis, changes or {})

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
    for extra in ('<c r="A556"/><c r="A556"><v>46356</v></c>',
                  '<c r="A556"><v>46356</v><v>46326</v></c>'):
        invoke(body=book("month-end", {"A556": None}, extra=extra), expected=6)

    full = invoke("--all-measures")
    assert full["meta"]["total"] == 13 and full["meta"]["missing_count"] == 0
    assert "personal classic cards" in full["meta"]["notice"]
    assert [r["value"] for r in full["results"][6:]] == [6102, -0.4, 0.6, -0.8, 175, 14.8, 5.6]
    limits = full["results"][9]
    assert (limits["series"], limits["unit"], limits["available_from"]) == ("CRCD.MOA40.nay", "%", "1992-04")
    personal = invoke("--basis", "“Dāily–average”", "--month", "2026‑10", "--all-measures", basis="daily-average")
    assert personal["meta"]["basis"] == "daily-average" and personal["meta"]["total"] == 14
    assert [r["value"] for r in personal["results"][5:]] == [5482, -1.9, 0.1, 2788, -2.7, -0.3, 2692, -0.9, -0.1]
    first = invoke("--all-measures", "--month", "1981-01")
    assert first["results"][6]["value"] == 95 and first["meta"]["missing_count"] == 11
    assert "CRCD.MOA40.nay" in first["meta"]["missing_series"]
    damaged = invoke("--all-measures", changes={"D556": "-101", "I556": "121.8", "J556": "-1"})
    assert damaged["meta"]["missing_series"] == ["CRCD.MOA42", "CRCD.MOA02.nsy"]
    assert damaged["results"][9]["value"] == 121.8
    invoke("--all-measures", changes={"I5": "other"}, expected=6)
    invoke("--all-measures", changes={"C4": "NZDm"}, expected=6)
    invoke(body=book("month-end", {}, publisher="Other"), expected=6)
    for hidden in ("row", "sheet"):
        invoke(body=book("month-end", {}, hidden=hidden), expected=6)
    for bad in (book("month-end", {}, cols='<cols><col min="7" max="7" hidden="1"/></cols>'),
                book("month-end", {}, extra='<c r="G556"><v>9</v></c>'),
                book("month-end", {"G556": None}, extra='<c r="G556"/><c r="G556"><v>9</v></c>'),
                book("month-end", {"G556": None}, extra='<c r="G556"><v>9</v><v>5</v></c>'),
                book("month-end", {"G556": None}, extra='<c r="G556" t="s"><v>99999</v></c>'),
                book("month-end", {"G556": None}, extra='<c r="G556" t="b"><v>1</v></c>')):
        result = invoke(body=bad)
        assert result["meta"]["missing_series"] == ["CRCD.MOI01"]
        assert result["results"][2]["value"] is None and result["results"][0]["value"] == 6278

    data = invoke()
    meta = data["meta"]
    assert meta["latest_data"] == "2026-12-21" and meta["latest_month"] == "2026-11"
    assert meta["paging_complete"] and meta["total"] == meta["returned"] == 6 and not meta["partial"]
    assert [r["value"] for r in data["results"]] == [6278, 40, 19.9, 20768, 30.2, 171]
    early = invoke("--month", "1981-01")
    assert early["meta"]["partial"] and early["results"][1]["value"] is None
    daily = invoke("--basis", "daily-average", basis="daily-average")
    assert daily["meta"]["latest_month"] == "2026-10" and daily["meta"]["population"] == "Personal only"
    assert [r["value"] for r in daily["results"]] == [5416, 2749, 2667, 20.1, 10.2]
    invoke("--basis", "daily-average", "--month", "2026-11", basis="daily-average", expected=2)
    invoke("--basis", "anything", expected=2)
    invoke("--month", "2026-13", expected=2)
    invoke("--page", "2", expected=2)
    invoke(year=2025, expected=6)
    assert "stale" in invoke(year=2027)["meta"]["notice"]
    for changes in ({"G556": None}, {"G556": "#N/A"}):
        partial = invoke(changes=changes)
        assert "Unknown observations (1)" in partial["meta"]["notice"]
        assert any(r[k] is None for r in partial["results"] for k in ('value',))
    for changes in ({"F4": "%"}, {"B5": "CRCD.MOA20"}, {"A17": None}, {"A556": "46326"}):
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
    invoke(basis="daily-average", expected=6)
    invoke(failure=cli.nzfetch.Blocked("blocked"), expected=4)
    invoke(failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert invoke(failure=limited, expected=4)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixture()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
