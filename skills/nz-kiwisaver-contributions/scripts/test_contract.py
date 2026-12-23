#!/usr/bin/env python3
"""Exercise IRD workbook parsing without network access."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, date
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
    assert meta["latest_data"] == "2026-11" and meta["period"] == "2026-11" and not meta["partial"]
    assert meta["paging_complete"] and meta["returned"] == meta["total"] == 8
    assert [r["amount"] for r in data["results"]] == [
        "578.02780016", "334.25912056", "4.45251216", "916.73943288",
        "0.34171859", "0.10526309", "0.44698168", "917.18641456"]
    assert all(r["unit"] == "NZD million" for r in data["results"])
    assert invoke("--month", "2025-11")["results"][-1]["amount"] == "778.39324856"
    annual = invoke("--year", "latest")
    assert annual["meta"]["figures_as_at"] == "2026-08" and annual["meta"]["period"] == "2026"
    assert [r["amount"] for r in annual["results"]] == [
        "6644.8", "3699.3", "58.5", "10402.6", "1017", "0", "0", "1.9", "1018.9", "11421.6"]
    assert invoke("--year", "2008")["results"][6]["amount"] == "551.5"
    for freq, args, index, col in (("monthly", [], 11, 14), ("annual", ["--year", "latest"], 4, 20)):
        fixture = json.loads((ROOT / f"tests/fixtures/{freq}.json").read_text())
        for note in (range(4, 8) if not args else range(16, 20)):
            ref = f"A{note}"
            reversed_note = fixture[ref].replace("do not include", "include").replace("exclude", "include")
            invoke(*args, changes={ref: reversed_note}, expected=6)
        for state in ("hidden", "veryHidden"):
            invoke(*args, body=book(freq, state=state), expected=6)
        for low, high in ((1, 1), (2, col), (col, col + 2)):
            cols = f'<cols><col min="{low}" max="{high}" hidden="true"/></cols>'
            invoke(*args, body=book(freq, cols=cols), expected=6)
        older = '<cols><col min="2" max="2" hidden="1"/></cols>'
        baseline = annual if args else data
        assert invoke(*args, body=book(freq, cols=older))["results"] == baseline["results"]
        partial = invoke(*args, body=book(freq, hide=index))
        assert partial["meta"]["partial"] and partial["meta"]["skipped"] == ["Employee deductions"]
        assert partial["results"] == baseline["results"][1:]
    for bad in (None, "#N/A", "NaN", "-30", "TBC", "1E-10"):
        partial = invoke(changes={"N12": bad})
        assert partial["meta"]["partial"] and partial["meta"]["skipped"] == ["Employer contributions"]
        assert partial["results"] == data["results"][:1] + data["results"][2:]
    assert invoke(changes={"N12": "1E-5"})["results"][1]["amount"] == "0.00001"
    assert invoke("--year", "2026", changes={"A8": "Other"})["meta"]["skipped"] == ["Government contribution"]
    for change in ({"A10": "USD"}, {"O12": "100"}, {"C10": None}, {"N10": "46328"}, {"A7": "No limits"}, {"A20": None}):
        invoke(changes=change, expected=6)
    for change in ({"A27": "Updated"}, {"T3": None}, {"C3": None}, {"A15": None}, {"A3": "Net payments"}):
        invoke("--year", "latest", changes=change, expected=6)
    for year in (2025, 2028):
        invoke(year=year, expected=6)
        invoke("--year", "latest", year=year, expected=6)
    for args in (["--year", "2007"], ["--year", "2027"], ["--month", "2025-10"], ["--month", "2026-13"],
                 ["--year", "2026", "--month", "2026-11"], ["--page", "2"]):
        invoke(*args, expected=2)
    invoke("--month", "2026-02", expected=6)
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
