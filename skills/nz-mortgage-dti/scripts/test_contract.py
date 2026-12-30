#!/usr/bin/env python3
"""Exercise C40 workbook parsing without network access."""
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
TABLES = json.loads((ROOT / "tests/fixtures/c40.json").read_text())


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
    assert meta["paging_complete"] and meta["total"] == meta["returned"] == 84 and not meta["partial"]
    assert all(r["area"] == "nz" for r in data["results"])
    total = invoke("--borrower", "total")["results"]
    assert [r["value"] for r in total] == [7124, 93, 20314, 239]
    assert [r["unit"] for r in total] == ["NZD million"] * 2 + ["committed loans"] * 2
    first = invoke("--borrower", "first-home")["results"]
    assert len(first) == 20 and [r["value"] for r in first[4:7]] == [89, 20, 3]
    assert first[12]["value"] == 0 and "LVR > 80%" in first[12]["label"]
    auck = invoke("--area", "auckland")["results"]
    assert len(auck) == 68 and all(r["area"] == "auckland" for r in auck)
    inv = invoke("--area", "auckland", "--borrower", "investors", "--month", "2026-11")["results"]
    assert len(inv) == 18 and [inv[i]["value"] for i in [3, 8, 12]] == [118, 10, 142]
    old = invoke("--month", "2017-06")
    assert old["meta"]["partial"] and old["meta"]["missing_count"] == 54
    assert old["results"][0]["value"] == 5097 and old["results"][6]["value"] is None
    for bad in (None, "#N/A", "-5", "TBC"):
        part = invoke(changes={"H119": bad})
        assert part["meta"]["partial"] and part["meta"]["missing_series"] == ["DTIN.MPV.FB"]
        assert part["results"][6]["value"] is None and part["results"][7]["value"] == 20
    assert not invoke(changes={"ER119": "#N/A"})["meta"]["partial"]
    invoke("--borrower", "total", changes={c+"119": None for c in ("B", "C", "CF", "CG")}, expected=6)

    assert invoke("--borrower", "“First–home buyers”")["results"] == first
    assert invoke("--borrower", "FHB", "--area", "AUCKLAND", "--month", "2026–11")["results"] == \
        invoke("--borrower", "first-home", "--area", "auckland")["results"]
    assert invoke("--area", "Tāmaki Makaurau", "--borrower", "Investor")["results"] == inv
    assert invoke("--area", "New Zealand", "--borrower", "first home buyer")["results"] == first
    for qualifier, group in (("with", "owner-with-investment"), ("without", "other-owner")):
        wording = f"Other owner–occupiers {qualifier} investment property collateral"
        assert invoke("--borrower", wording)["results"] == invoke("--borrower", group)["results"]
    invoke("--borrower", "other owner occupiers", expected=2)  # Two collateral groups.
    invoke("--area", "Tāmaki Makaurau", "--borrower", "TOTAL", expected=2)
    invoke("--month", "2018–09", "--borrower", "Investor", expected=2)
    assert "October 2018" in old["meta"]["notice"] and "October 2018" not in meta["notice"]
    bad_string = invoke(changes={"H119": ("s", "999999")})
    assert bad_string["meta"]["missing_series"] == ["DTIN.MPV.FB"]
    assert bad_string["meta"]["missing_count"] == 1 and bad_string["results"][7]["value"] == 20
    invoke("--month", "2026 11", expected=2)

    for month in ("2017-05", "2026-12", "2026-13", "unknown"):
        invoke("--month", month, expected=2)
    invoke("--area", "auckland", "--borrower", "total", expected=2)
    invoke("--month", "2018-09", "--borrower", "investors", expected=2)
    invoke("--area", "south", expected=2)
    invoke("--borrower", "business", expected=2)
    invoke("--page", "2", expected=2)
    invoke(year=2025, expected=6)
    assert "stale" in invoke(year=2027)["meta"]["notice"]
    for changes in ({"F4": "NZD"}, {"H5": "other"}, {"ZZ5": "added"}, {"I5": "DTIN.MPV.FB"},
                    {"A17": None}, {"A119": None}, {"C1": "Other"}, {"ER2": "new band"}):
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
