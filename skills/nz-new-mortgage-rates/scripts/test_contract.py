#!/usr/bin/env python3
"""Exercise B30 workbook parsing without network access."""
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
TABLES = json.loads((ROOT / "tests/fixtures/b30.json").read_text())


def book(changes):
    source, info = TABLES
    cells = source.copy()
    # Fill just the intervening month headers between the two excerpted observations.
    start = cli.excel_date(cells["A6"])
    for row in range(7, 72):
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


def invoke(*args, expected=0, changes=None, body=None, final=cli.WORKBOOK, failure=None, year=2026, now=None):
    out = io.StringIO()
    if body is None:
        body = book(changes or {})
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "", final), side_effect=failure):
        clock.now.return_value = now or datetime(year, 12, 24, tzinfo=cli.NZ)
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
    assert meta["latest_data"] == "2026-12-04" and meta["latest_month"] == meta["month"] == "2026-10"
    assert meta["paging_complete"] and meta["total"] == meta["returned"] == 5
    assert not meta["partial"] and meta["missing_count"] == 0 and meta["missing_series"] == []
    assert [r["rate_percent"] for r in data["results"]] == [6.03, 4.84, 4.86, 5.05, 5.17]
    for day in (18, 19, 25):
        lag = invoke(now=datetime(2027, 1, day, 0, 5, tzinfo=cli.NZ))
        assert ("Possibly stale" in lag["meta"]["notice"]) == (day > 18)
    assert "stale" in invoke(now=datetime(2027, 1, 26, tzinfo=cli.NZ))["meta"]["notice"]
    early = invoke("--month", "2021-04")
    assert [r["rate_percent"] for r in early["results"]] == [4.18, 3.33, 2.33, 2.71, 2.53]
    for month in ("2021-03", "2026-11", "2026-13", "unknown"):
        invoke("--month", month, expected=2)
    invoke("--page", "2", expected=2)
    invoke(year=2025, expected=6)
    assert "stale" in invoke(year=2027)["meta"]["notice"]
    with patch.dict(TABLES[1], B1="Other publisher"):
        invoke(expected=6)
    for changes in ({"F72": None}, {"D72": "0"}, {"D72": "0.00000000001"}, {"C72": ".."}, {"F72": "#N/A"}):
        partial = invoke(changes=changes)
        assert "Unknown observations (1)" in partial["meta"]["notice"]
        assert any(r[k] is None for r in partial["results"] for k in ('rate_percent',))
    for changes in ({"F4": "NZD"}, {"B5": "NCFA.MAM1PR.C6"}, {"G5": "added"}, {"B2": "6 months"},
                    {"A17": None}, {"A72": "46327"}):
        invoke(changes=changes, expected=6)
    invoke(changes={col + "72": None for col in cli.TERMS}, expected=6)
    for cell in [("s", "99999"), ("b", "1")]:
        part = invoke(changes={"D72": cell})
        assert part["meta"]["partial"]
        assert part["meta"]["missing_count"] == 1 and part["meta"]["missing_series"] == ["NCFA.MAM1PR.D1"]
        assert part["results"] == [dict(row, rate_percent=None) if row["series"] == "NCFA.MAM1PR.D1" else row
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
