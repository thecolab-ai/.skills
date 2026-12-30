#!/usr/bin/env python3
"""Exercise C5 workbook parsing without network access."""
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
TABLES = json.loads((ROOT / "tests/fixtures/c5.json").read_text())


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


def invoke(*args, expected=0, changes=None, body=None, final=cli.WORKBOOK, failure=None, year=2026):
    out = io.StringIO()
    if body is None:
        body = book(changes or {})
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "", final), side_effect=failure):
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
    assert meta["latest_data"] == "2026-12-23" and meta["latest_month"] == meta["month"] == "2026-11"
    assert meta["paging_complete"] and meta["total"] == meta["returned"] == 18 and not meta["partial"]
    assert [r["value"] for r in data["results"][-5:]] == [5, 2.8, 4.9, 5.7, 3.4]
    assert [r["unit"] for r in data["results"]] == ["NZD million"] * 13 + ["%"] * 5
    for sector, expected in (("housing", [407834, 402661, 5173, 5]), ("consumer", [15075, 7571, 7504, 2.8]),
                             ("combined", [422909, 410232, 12677, 4.9]), ("business", [150210, 140121, 10089, 5.7]),
                             ("agriculture", [65675, 3.4])):
        group = invoke("--sector", sector)["results"]
        assert [r["value"] for r in group] == expected and all(r["sector"] == sector for r in group)
    old = invoke("--month", "1990-12")
    assert "December 1990" in old["meta"]["notice"] and "lender splits" in old["meta"]["notice"]
    assert "Coverage starts" not in meta["notice"]
    for label, sector in (("Housing ($m)", "housing"), ("Personal consumer ($m)", "consumer"),
                          ("Housing and personal consumer ($m)", "combined"),
                          ("Business ($m)", "business"), ("Agriculture ($m)", "agriculture")):
        assert invoke("--sector", label)["results"] == [r for r in data["results"] if r["sector"] == sector]
    invoke("--sector", "Unknown ($m)", expected=2)
    invoke("--sector", "Housing (%)", expected=2)
    for label, sector in (("“Persōnal–consumer”", "consumer"), ("HOUSING", "housing"),
                          ("Housing &amp; personal consumer", "combined"),
                          ("Housing and personal consumer", "combined")):
        selected = invoke("--sector", label)
        assert selected["meta"]["sector"] == sector
        assert selected["results"] == [r for r in data["results"] if r["sector"] == sector]
    invoke("--sector", "’", expected=2)
    invoke("--sector", "Personal consumer", "--month", "1998-05", expected=2)
    assert old["meta"]["partial"] and old["meta"]["missing_count"] == 16
    assert old["results"][6]["value"] == 21363 and old["results"][12]["value"] == 5014
    first = invoke("--month", "1998-06", "--sector", "consumer")
    assert "a year after" in first["meta"]["notice"]
    assert [r["value"] for r in first["results"]] == [6483, 4113, 2370, None]
    assert first["meta"]["missing_series"] == ["CRDS.MALP2.ay"]
    assert invoke("--month", "2021-02", "--sector", "consumer")["results"][-1]["value"] == -12.5
    for bad in (None, "#N/A", "-5", "TBC"):
        part = invoke(changes={"F437": bad})
        assert part["meta"]["partial"] and part["meta"]["missing_series"] == ["BSPA.MAN1A4.P2"]
        assert part["results"][4]["value"] is None and part["results"][5]["value"] == 7504
    assert not invoke("--sector", "business", changes={"F437": "#N/A"})["meta"]["partial"]
    assert invoke(changes={"S437": "0"})["results"][-1]["value"] == 0
    assert invoke(changes={"P437": "2.8000000000000003"})["results"][-4]["value"] == 2.8
    invalid = invoke(changes={"P437": "2.81"})
    assert invalid["meta"]["partial"] and invalid["results"][-4]["value"] is None
    invoke("--sector", "agriculture", changes={"N437": None, "S437": "#N/A"}, expected=6)
    for month in ("1990-11", "2026-12", "2026-13", "unknown"):
        invoke("--month", month, expected=2)
    invoke("--month", "1998-05", "--sector", "consumer", expected=2)
    invoke("--sector", "banks", expected=2)
    invoke("--page", "2", expected=2)
    invoke(year=2025, expected=6)
    assert "stale" in invoke(year=2027)["meta"]["notice"]
    for changes in ({"F4": "NZD"}, {"H5": "other"}, {"T5": "added"}, {"I5": "CRDS.MALP0"},
                    {"A17": None}, {"A437": None}, {"C1": "Other"}, {"P2": "business"}, {"R4": "NZDm"}):
        invoke(changes=changes, expected=6)
    for cell in [("s", "99999")]:
        part = invoke(changes={"F437": cell})
        assert part["meta"]["partial"]
        assert part["meta"]["missing_count"] == 1 and part["meta"]["missing_series"] == ["BSPA.MAN1A4.P2"]
        assert part["results"] == [dict(row, value=None) if row["series"] == "BSPA.MAN1A4.P2" else row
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
