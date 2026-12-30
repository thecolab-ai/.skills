#!/usr/bin/env python3
"""Exercise C13 workbook parsing without network access."""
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
TABLES = json.loads((ROOT / "tests/fixtures/c13.json").read_text())


def book(changes, view="used", cols="", extra="", hidden=""):
    source, info = TABLES[view]
    cells = source.copy()
    # Fill just the intervening month headers between the excerpted observations.
    start = cli.excel_date(cells["A6"])
    for row in range(8, max(int(k[1:]) for k in cells if k.startswith("A"))):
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


def invoke(*args, expected=0, changes=None, body=None, failure=None, year=2026, final_url=None):
    out = io.StringIO()
    if body is None:
        body = book(changes or {}, "issued" if "issued" in args else "used")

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
    for extra in ('<c r="A401"/><c r="A401"><v>46356</v></c>',
                  '<c r="A401"><v>46356</v><v>46326</v></c>'):
        invoke(body=book({"A401": None}, extra=extra), expected=6)

    pasted = invoke("--view", "“Īssued”", "--month", "2026–11", body=book({}, "issued"))
    assert pasted["meta"]["view"] == "issued" and pasted["results"][1]["actual_nzd_million"] == 776
    assert pasted["meta"]["missing_count"] == 3 and "Overseas billings" in pasted["meta"]["notice"]
    assert pasted["meta"]["missing_series"] == ["CRCD.MOB11.ns", "CRCD.MOB11.nsy", "CRCD.MOB11.nsm"]
    for hidden in ("row", "sheet"):
        invoke(body=book({}, hidden=hidden), expected=6)
    for bad in (book({}, cols='<cols><col min="2" max="2" hidden="1"/></cols>'),
                book({}, extra='<c r="B401"><v>9</v></c>'),
                book({"B401": None}, extra='<c r="B401"/><c r="B401"><v>9</v></c>'),
                book({"B401": None}, extra='<c r="B401"><v>9</v><v>5</v></c>'),
                book({"B401": None}, extra='<c r="B401" t="s"><v>99999</v></c>'),
                book({"B401": None}, extra='<c r="B401" t="b"><v>1</v></c>')):
        result = invoke(body=bad)
        assert result["meta"]["missing_count"] == 4 and result["meta"]["missing_series"][0] == "CRCD.MOB10"
        assert result["results"][0]["actual_nzd_million"] is None
        assert result["results"][2]["actual_nzd_million"] == 5053

    for view, cell, overseas in (("used", "J401", 708), ("issued", "J556", 776)):
        partial = invoke("--view", view, changes={cell: None})
        assert [r["actual_nzd_million"] for r in partial["results"]] == [4345, overseas, None]
        assert partial["results"][-1]["partial"] and cell in partial["meta"]["notice"]
    invoke(changes={c + "401": None for c in "BCDEFGHIJKLM"}, expected=6)
    for cell, value in (("B401", "-1"), ("M401", "..")):
        assert cell in invoke(changes={cell: value})["meta"]["missing_cells"]
    changes = invoke(changes={"D401": "-100", "E401": "120", "M401": "-100.1"})
    assert changes["results"][0]["annual_change_adjusted_pct"] == -100
    assert changes["results"][0]["monthly_change_adjusted_pct"] == 120
    assert changes["results"][2]["monthly_change_adjusted_pct"] is None
    assert "CRCD.MOB02.nsm" in changes["meta"]["missing_series"]
    data = invoke()
    meta = data["meta"]
    assert meta["latest_data"] == "2026-12-21" and meta["latest_month"] == meta["month"] == "2026-11"
    assert meta["paging_complete"] and meta["total"] == meta["returned"] == 3 and meta["partial"]
    local, overseas, total = data["results"]
    assert local["actual_nzd_million"] == 4345 and local["monthly_change_adjusted_pct"] == -0.6
    assert overseas["actual_nzd_million"] == 708 and overseas["adjusted_nzd_million"] is None
    assert total["adjusted_nzd_million"] == 4615 and total["annual_change_adjusted_pct"] == 1.8
    assert total["actual_nzd_million"] == 5053 and not total["partial"]
    issued = invoke("--view", "issued")
    assert "issued-in-nz" in issued["meta"]["workbook_url"]
    assert [r["actual_nzd_million"] for r in issued["results"]] == [4345, 776, 5121]
    early = invoke("--view", "issued", "--month", "1981-02")["results"]
    assert early[0]["actual_nzd_million"] is None and early[-1]["monthly_change_adjusted_pct"] == 0
    assert invoke("--month", "1993-12")["results"][-1]["actual_nzd_million"] == 512
    for month in ("1993-11", "2026-12", "2026-13", "unknown"):
        invoke("--month", month, expected=2)
    invoke("--view", "foreign", expected=2)
    invoke("--page", "2", expected=2)
    invoke("--view", "issued", body=book({}), expected=6)
    invoke(year=2025, expected=6)
    assert "stale" in invoke(year=2027)["meta"]["notice"]
    for changes in ({"F4": "NZD"}, {"H5": "CRCD.MOB11.nsy"}, {"N5": "added"}, {"B2": "A1. Other"},
                    {"A17": None}, {"A401": None}):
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
