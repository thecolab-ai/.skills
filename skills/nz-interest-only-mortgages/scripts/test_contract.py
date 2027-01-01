#!/usr/bin/env python3
"""Exercise C32 workbook parsing without network access."""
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
TABLES = json.loads((ROOT / "tests/fixtures/c32.json").read_text())


def book(changes):
    source, info = TABLES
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
    data = invoke("new")
    meta = data["meta"]
    assert meta["latest_data"] == "2026-12-23" and meta["latest_month"] == meta["month"] == "2026-11"
    assert meta["paging_complete"] and meta["total"] == meta["returned"] == 14 and not meta["partial"]
    assert [r["value"] for r in data["results"][:3]] == [7124, 1340, 5785]
    invoke("new", changes={"E142": "1"}, expected=6)
    assert data["results"][10]["value"] == 827 and data["results"][10]["unit"] == "NZD million"
    assert data["results"][-1]["value"] == 1.7 and data["results"][-1]["unit"] == "%"
    existing = invoke("existing")
    assert existing["meta"]["month"] == existing["meta"]["latest_month"] == "2026-09"
    assert [r["value"] for r in existing["results"]] == [401737, 65113, 336624, 10.4, 4.8, 11.5]
    assert invoke("new", "--month", "2015-07")["results"][1]["value"] == 2437
    assert invoke("existing", "--month", "2015-09")["results"][1]["value"] == 57795
    for view, index in (("existing", "140"), ("new", "142")):
        for i, col in enumerate(cli.COLUMNS[view]):
            for bad in (None, "#N/A", "-5", "TBC"):
                part = invoke(view, changes={col + index: bad})
                assert part["meta"]["partial"] and part["meta"]["missing_labels"] == [cli.HEADINGS[col][1]]
                assert part["results"][i]["value"] is None
                assert part["results"][i-1]["value"] is not None
        invoke(view, changes={k+index: None for k in cli.COLUMNS[view]}, expected=6)
    assert invoke("existing", changes={"T140": "101"})["meta"]["partial"]
    assert invoke("new", changes={"M142": "0"})["results"][11]["value"] == 0
    for month in ("2015-06", "2026-12", "2026-13", "unknown"):
        invoke("new", "--month", month, expected=2)
    invoke("existing", "--month", "2026-11", expected=2)
    invoke("unknown", expected=2)
    invoke("new", "--page", "2", expected=2)
    invoke("new", year=2025, expected=6)
    assert "stale" in invoke("new", year=2027)["meta"]["notice"]
    for changes in ({"F4": "NZD"}, {"H5": "other"}, {"V5": "added"},
                    {"A17": None}, {"A142": None}, {"C1": "Other"}):
        invoke("new", changes=changes, expected=6)
    invoke("existing", changes={"U2": "other"}, expected=6)
    invoke("new", body=b"", expected=6)
    broken = io.BytesIO()
    with cli.ZipFile(broken, "w") as archive:
        archive.writestr("xl/workbook.xml", '<?xml version="1.0" encoding="unknown-encoding"?><workbook/>')
    invoke("new", body=broken.getvalue(), expected=6)
    invoke("new", body="<title>Website unavailable - Reserve Bank of New Zealand - Te Pūtea Matua</title>".encode(), expected=6)
    invoke("new", final_url="https://www.rbnz.govt.nz/", expected=6)
    workbook = invoke("new")["meta"]["workbook_url"]
    invoke("new", final_url=workbook + "?download=1")
    invoke("new", failure=cli.nzfetch.Blocked("blocked"), expected=4)
    invoke("new", failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert invoke("existing", failure=limited, expected=4)["error"]["retry_after"] == "60"
if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixture()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
