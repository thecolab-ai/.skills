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


def book(group="type", changes=None, *, hide=None, cols="", state="visible"):
    cells = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
    cells[group].update(changes or {})
    strings, sheets, links, buffer = [], [], [], io.BytesIO()
    with cli.ZipFile(buffer, "w") as archive:
        for i, (name, data) in enumerate(cells.items(), 1):
            entries = {}
            for key, v in data.items():
                if v is None:
                    continue
                row = entries.setdefault(int(key[1:]), [])
                if v == "#N/A":
                    row.append(f'<c r="{key}" t="e"><v>#N/A</v></c>')
                elif v.isdigit():
                    row.append(f'<c r="{key}"><v>{v}</v></c>')
                else:
                    row.append(f'<c r="{key}" t="s"><v>{len(strings)}</v></c>')
                    strings.append(f"<si><t>{v}</t></si>")
            rows = "".join(f'<row r="{n}" hidden="{int(name == group and n == hide)}">{"".join(parts)}</row>'
                           for n, parts in entries.items())
            visible = state if name == group else "visible"
            sheets.append(f'<sheet name="{cli.TABLES[name][0]}" state="{visible}" r:id="rId{i}"/>')
            links.append(f'<rel Id="rId{i}" Target="worksheets/sheet{i}.xml"/>')
            columns = cols if name == group else ""
            archive.writestr(f"xl/worksheets/sheet{i}.xml",
                             f"<worksheet>{columns}<sheetData>{rows}</sheetData></worksheet>")
        archive.writestr("xl/workbook.xml", '<workbook xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                         f'<workbookPr/><sheets>{"".join(sheets)}</sheets></workbook>')
        archive.writestr("xl/_rels/workbook.xml.rels", "<rels>" + "".join(links) + "</rels>")
        archive.writestr("xl/sharedStrings.xml", "<sst>" + "".join(strings) + "</sst>")
    return buffer.getvalue()


def invoke(*args, expected=0, changes=None, body=None, failure=None, year=2026):
    out = io.StringIO()
    if body is None:
        body = book(changes=changes)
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
    assert meta["returned"] == meta["total"] == 14 and meta["paging_complete"]
    assert [r["members"] for r in data["results"]] == [
        1114, 83611, 84725, 2327, 939, 636, 5266, 471, 748, 520, 691, 156, 72971, 84725]
    assert [i for i, r in enumerate(data["results"]) if r["is_total"]] == [2, 13]
    previous = invoke("--month", "2025-11")
    assert previous["results"][-2]["label"] == "12" and previous["results"][-2]["members"] == 72392
    assert previous["results"][2]["members"] == 83179
    for group in cli.TABLES:
        invoke(body=book(group, state="hidden"), expected=6)
        invoke(body=book(group, cols='<cols><col min="14" max="14" hidden="true"/></cols>'), expected=6)
    for year in (2025, 2028):
        invoke(year=year, expected=6)
    for bad in (None, "#N/A", "NaN", "-30", "TBC", "1.5"):
        partial = invoke(changes={"N10": bad})
        assert partial["meta"]["partial"] and partial["meta"]["skipped"] == ["type Financial Hardship"]
        assert partial["results"] == data["results"][1:]
    assert invoke(body=book("duration", hide=13))["meta"]["skipped"] == ["duration 3"]
    assert invoke(body=book("duration", changes={"N23": None}))["meta"]["skipped"] == ["duration Total"]
    assert invoke(changes={"N10": "0", "N11": "84725"})["results"][0]["members"] == 0
    for change in ({"A9": "Units"}, {"O11": "100"}, {"C9": None}, {"N9": "46328"},
                   {"N12": "84726"}, {"A14": None}, {"N11": "83612"}):
        invoke(changes=change, expected=6)
    for change in ({"A12": "Years"}, {"N12": None}, {"N23": "84726"}, {"N13": "999"}):
        invoke(body=book("duration", change), expected=6)
    for args in (["--month", "2025-10"], ["--month", "2026-13"], ["--month", "unknown"], ["--page", "2"]):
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
