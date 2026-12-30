#!/usr/bin/env python3
"""Exercise C41 workbook parsing without network access."""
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
TABLES = json.loads((ROOT / "tests/fixtures/c41.json").read_text())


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
    data = invoke()
    meta = data["meta"]
    # Excel may store a whole number as text. Use its value, never the string index.
    stored = invoke(changes={"B119": ("text", "123"), "C119": ("text", "0")})
    assert [r["value"] for r in stored["results"][:2]] == [123, 0]
    assert not stored["meta"]["partial"]
    for bad in (("s", "-1"), ("s", "9" * 5000), ("b", "1")):
        gap = invoke(changes={"B119": bad})
        assert gap["meta"]["missing_count"] == 1
    invoke(changes={"B5": ("s", "999999")}, expected=6)
    assert meta["latest_data"] == "2026-12-23" and meta["latest_month"] == meta["month"] == "2026-11"
    assert meta["paging_complete"] and meta["total"] == meta["returned"] == 63 and not meta["partial"]
    first = invoke("--borrower", "first-home")["results"]
    assert [r["value"] for r in first[:10]] == [60, 109, 129, 75, 19, 182, 149, 136, 127, 119]
    assert [r["unit"] for r in first] == ["NZD million"] * 5 + ["NZD thousand"] * 5 + ["NZD million"] * 9
    assert first[11]["label"] == "E2. $65,000 < BGI <= $90,000" and first[11]["value"] == 108
    other = invoke("--borrower", "other-owner")["results"]
    assert other[5]["value"] == 208 and other[-1]["value"] == 1165
    together = invoke("--borrower", "combined")["results"]
    assert len(together) == 25 and together[-1]["value"] == 161
    assert together[5]["label"] == "G6. $90,000 <= BGI < $140,000, TDTI <= 3"
    assert together[5]["value"] == 106
    old = invoke("--month", "2017-06")
    assert old["results"][0]["value"] == 56 and old["results"][-1]["value"] == 97
    for bad in (None, "#N/A", "-5", "TBC"):
        part = invoke(changes={"G119": bad})
        assert part["meta"]["partial"] and part["meta"]["missing_series"] == ["DTINI.MPA.BB"]
        assert part["results"][5]["value"] is None and part["results"][6]["value"] == 149
    assert not invoke("--borrower", "combined", changes={"G119": "#N/A"})["meta"]["partial"]
    assert invoke(changes={"BL119": "0"})["results"][-1]["value"] == 0
    invoke("--month", "2017-07", expected=6)  # Fixture has no observations for this month.

    assert invoke("--borrower", "“First–home buyers”")["results"] == first
    assert invoke("--borrower", "FHB", "--month", "2026–11")["results"] == first
    assert invoke("--borrower", "First home buyer")["results"] == first
    assert invoke("--borrower", "other  ōwner–occupiers")["results"] == other
    assert invoke("--borrower", "Other owner occupier without investment property collateral")["results"] == other
    assert invoke("--borrower", "Other owner occupiers without investment collateral")["results"] == other
    assert invoke("--borrower", "Borrower without investment property collateral")["results"] == together
    invoke("--borrower", "Other owner occupiers with investment collateral", expected=2)
    assert invoke("--borrower", "‘COMBINED’")["results"] == together
    invoke("--borrower", "other owner occupier with investment property collateral", expected=2)
    bad_string = invoke(changes={"G119": ("s", "999999")})
    assert bad_string["meta"]["missing_series"] == ["DTINI.MPA.BB"]
    assert bad_string["meta"]["missing_count"] == 1 and bad_string["results"][6]["value"] == 149
    invoke("--month", "2026 11", expected=2)

    for month in ("2017-05", "2026-12", "2026-13", "unknown"):
        invoke("--month", month, expected=2)
    invoke("--borrower", "investors", expected=2)
    invoke("--page", "2", expected=2)
    invoke(year=2025, expected=6)
    assert "stale" in invoke(year=2027)["meta"]["notice"]
    for changes in ({"F4": "NZD"}, {"H5": "other"}, {"BM5": "added"}, {"I5": "DTINI.MPA.BB"},
                    {"A17": None}, {"A119": None}, {"C1": "Other"}, {"P2": "business"}, {"R4": "NZDm"}):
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
