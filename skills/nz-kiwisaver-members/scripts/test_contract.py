#!/usr/bin/env python3
"""Exercise IRD workbook parsing without network access."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]


def book(freq, changes=None, *, hide=None, cols="", state="visible"):
    cells = json.loads((ROOT / f"tests/fixtures/{freq}.json").read_text())
    cells.update(changes or {})
    strings, entries, buffer = [], {}, io.BytesIO()
    for key, v in cells.items():
        if v is None:
            continue
        row = entries.setdefault(int(key[1:]), [])
        if v == "#N/A":
            row.append(f'<c r="{key}" t="e"><v>#N/A</v></c>')
            continue
        try:
            float(v)
        except ValueError:
            row.append(f'<c r="{key}" t="s"><v>{len(strings)}</v></c>')
            strings.append(f"<si><t>{v}</t></si>")
        else:
            row.append(f'<c r="{key}"><v>{v}</v></c>')
    rows = "".join(f'<row r="{n}" hidden="{int(n == hide)}">{"".join(parts)}</row>'
                   for n, parts in entries.items())
    with cli.ZipFile(buffer, "w") as archive:
        archive.writestr("xl/workbook.xml", '<workbook xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                         f'<workbookPr/><sheets><sheet name="{cli.BOOKS[freq][1]}" state="{state}" r:id="rId3"/></sheets></workbook>')
        archive.writestr("xl/_rels/workbook.xml.rels", '<rels><rel Id="rId3" Target="worksheets/sheet1.xml"/></rels>')
        archive.writestr("xl/worksheets/sheet1.xml", f"<worksheet>{cols}<sheetData>{rows}</sheetData></worksheet>")
        archive.writestr("xl/sharedStrings.xml", "<sst>" + "".join(strings) + "</sst>")
    return buffer.getvalue()


def invoke(*args, expected=0, changes=None, body=None, failure=None, year=2026):
    out = io.StringIO()
    if body is None:
        body = book("annual" if "--year" in args else "monthly", changes)
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "", ""), side_effect=failure):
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
    assert meta["latest_data"] == meta["period"] == "2026-11" and not meta["partial"]
    assert meta["returned"] == meta["total"] == 9 and meta["paging_complete"]
    assert [r["members"] for r in data["results"]] == [
        164587, 397479, 728908, 783115, 603838, 554444, 266546, 540, 3499457]
    assert data["results"][-1]["is_total"] and "July 2026" in meta["source_notes"][1]
    assert invoke("--month", "2025-11")["results"][-1]["members"] == 3427406
    june = invoke("--month", "2026-06")
    annual = invoke("--year", "latest")
    assert annual["meta"]["period"] == "2026-06-30"
    assert [r["members"] for r in june["results"]] == [r["members"] for r in annual["results"]]
    old = invoke("--year", "2012")
    assert not old["meta"]["partial"] and old["meta"]["returned"] == 8
    assert old["results"][5]["combined_with_65_plus"] and old["results"][5]["members"] == 350372
    assert old["results"][6]["age_band"] == "No information"
    assert invoke("--year", "2016")["results"][6]["members"] == 108715
    invoke("--year", "2012", changes={"B10": "0"}, expected=6)
    for freq, args, index, col in (("monthly", [], 8, 14), ("annual", ["--year", "2026"], 4, 16)):
        invoke(*args, body=book(freq, state="hidden"), expected=6)
        cols = f'<cols><col min="{col}" max="{col}" hidden="true"/></cols>'
        invoke(*args, body=book(freq, cols=cols), expected=6)
        partial = invoke(*args, body=book(freq, hide=index))
        assert partial["meta"]["partial"] and partial["meta"]["skipped"] == ["0 - 17"]
        for year in (2025, 2028):
            invoke(*args, year=year, expected=6)
    for bad in (None, "#N/A", "NaN", "-30", "TBC", "1.5"):
        partial = invoke(changes={"N10": bad})
        assert partial["meta"]["partial"] and partial["meta"]["skipped"] == ["25 - 34"]
        assert partial["results"] == data["results"][:2] + data["results"][3:]
    assert invoke(changes={"N16": None})["meta"]["skipped"] == ["Total"]
    assert invoke(changes={"N15": "0", "N16": "3498917"})["results"][-2]["members"] == 0
    assert invoke("--year", "2026", changes={"A8": "Other"})["meta"]["skipped"] == ["45 - 54"]
    for change in ({"A7": "USD"}, {"O12": "100"}, {"C7": None}, {"N7": "46328"},
                   {"N16": "3499456"}, {"A18": None}, {f"N{i}": None for i in range(8, 17)}):
        invoke(changes=change, expected=6)
    for change in ({"A15": "Updated"}, {"P3": None}, {"C3": None}, {"A3": "Net payments"}):
        invoke("--year", "latest", changes=change, expected=6)
    for args in (["--year", "2011"], ["--year", "2027"], ["--month", "2025-10"], ["--month", "2026-13"],
                 ["--year", "2026", "--month", "2026-11"], ["--page", "2"]):
        invoke(*args, expected=2)
    invoke(body=b"", expected=6)
    invoke(failure=cli.nzfetch.Blocked("blocked"), expected=4)
    invoke(failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert invoke(failure=limited, expected=4)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixture()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
