#!/usr/bin/env python3
"""Exercise S45 and S46 workbook parsing without network access."""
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
TABLES = {m: json.loads((ROOT / f"tests/fixtures/s{n}.json").read_text())
          for m, n in [("value", 45), ("accounts", 46)]}


def book(metric, changes):
    source, info = TABLES[metric]
    cells = source.copy()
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
                if v == "#N/A":
                    entries.append(f'<c r="{key}" t="e"><v>#N/A</v></c>')
                    continue
                if v is None:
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


def invoke(*args, expected=0, changes=None, body=None, failure=None, year=2026, final_url=None):
    out = io.StringIO()
    if body is None:
        body = book(args[0] if args[0] in TABLES else "value", changes or {})

    def reply(url, **kwargs):
        return body, "", url if final_url is None else final_url

    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=failure or reply):
        clock.now.return_value = datetime(year, 12, 24, tzinfo=cli.NZ)
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] == cli.TABLES.get(args[0], cli.TABLES["value"])[1]
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_fixture():
    for metric, first, last, unit in (("value", 137779, 30167, "NZD million"),
                                      ("accounts", 10391806, 1776, "accounts")):
        data = invoke(metric)
        rows, meta = data["results"], data["meta"]
        assert meta["latest_data"] == "2026-12-23" and meta["latest_month"] == meta["month"] == "2026-11"
        assert meta["paging_complete"] and meta["total"] == meta["returned"] == 55 and not meta["partial"]
        assert rows[0]["value"] == first and rows[-1]["value"] == last
        assert all(r["unit"] == unit for r in rows) and rows[-1]["band_nzd"] == "$5m+"
        assert len(invoke(metric, "--sector", "combined")["results"]) == 3
        for bad in (None, "#N/A", "-5", "TBC"):
            part = invoke(metric, changes={"W113": bad})
            assert part["meta"]["partial"] and part["meta"]["missing_series"] == [rows[21]["series"]]
            assert part["results"][21]["value"] is None and part["results"][22] == rows[22]
        invoke(metric, "--sector", "combined", "--type", "term", changes={"AN113": None}, expected=6)
        for month in ("2017-11", "2026-12", "2026-13", "unknown"):
            invoke(metric, "--month", month, expected=2)
        invoke(metric, year=2025, expected=6)
        assert "stale" in invoke(metric, year=2027)["meta"]["notice"]
        for changes in ({"F4": "NZD"}, {"H5": "other"}, {"BE5": "added"}, {"B5": rows[1]["series"]},
                        {"A17": None}, {"A113": None}, {"C1": "Other"}, {"AP2": "$0 - 1,000"}):
            invoke(metric, changes=changes, expected=6)
    savings = invoke("value", "--sector", "household", "--type", "savings")["results"]
    assert len(savings) == 9 and [r["value"] for r in savings[:3]] == [85052, 527, 5920]
    term = invoke("accounts", "--sector", "other", "--type", "term")["results"]
    assert len(term) == 8 and term[1]["band_nzd"] == "$0 - 10,000" and term[1]["value"] == 10531
    assert invoke("accounts", "--month", "2017-12")["results"][0]["value"] == 6644037
    assert invoke("accounts", changes={"BD113": "0"})["results"][-1]["value"] == 0
    assert not invoke("value", "--type", "savings", changes={"B113": "#N/A"})["meta"]["partial"]
    invoke("accounts", body=book("value", {}), expected=6)
    invoke("accounts", "--type", "call", expected=2)
    invoke("value", "--sector", "local", expected=2)
    invoke("rates", expected=2)
    invoke("value", "--page", "2", expected=2)
    invoke("accounts", body=b"", expected=6)
    broken = io.BytesIO()
    with cli.ZipFile(broken, "w") as archive:
        archive.writestr("xl/workbook.xml", '<?xml version="1.0" encoding="unknown-encoding"?><workbook/>')
    invoke("accounts", body=broken.getvalue(), expected=6)
    invoke("accounts", body="<title>Website unavailable - Reserve Bank of New Zealand - Te Pūtea Matua</title>".encode(), expected=6)
    invoke("accounts", final_url="https://www.rbnz.govt.nz/", expected=6)
    workbook = invoke("accounts")["meta"]["workbook_url"]
    invoke("accounts", final_url=workbook + "?download=1")
    invoke("value", failure=cli.nzfetch.Blocked("blocked"), expected=4)
    invoke("accounts", failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert invoke("accounts", failure=limited, expected=4)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixture()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
