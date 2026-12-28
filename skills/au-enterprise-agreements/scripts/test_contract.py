#!/usr/bin/env python3
"""Check the annual report layout, date fields and published identifiers."""
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
import io
import json
from pathlib import Path
import sys
from unittest.mock import patch
from xml.sax.saxutils import escape
import zipfile

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
TODAY = date(2026, 12, 23)
URL = cli.HOST + "/documents/agreements/resources/agreements2026.xlsx"


def workbook(change=None, empty=False):
    data = io.BytesIO()
    strings = []
    lines = []
    source = [[], [SAMPLE["heading"]], [], [], SAMPLE["headers"], *SAMPLE["rows"], []]
    if empty:
        source = source[:5]
    for i, row in enumerate(source, 1):
        cells = []
        for k, v in zip("ABCDEFGH", row):
            ref = f'{k}{i}'
            if v is None:
                cells.append(f'<c r="{ref}" s="3"/>')
            elif isinstance(v, int):
                cells.append(f'<c r="{ref}"><v>{v}</v></c>')
            else:
                cells.append(f'<c r="{ref}" t="s"><v>{len(strings)}</v></c>')
                strings.append(f"<si><t>{escape(v)}</t></si>")
        lines.append(f'<row r="{i}">{"".join(cells)}</row>')
    parts = {
        "workbook": f'<workbook><sheets><sheet name="{SAMPLE["sheet"]}"/></sheets></workbook>',
        "sharedStrings": f'<sst>{"".join(strings)}</sst>',
        "worksheets/sheet1": f'<worksheet><dimension ref="A1:H{len(lines)}"/><sheetData>{"".join(lines)}</sheetData></worksheet>'
    }
    with zipfile.ZipFile(data, "w") as archive:
        for path, part in parts.items():
            archive.writestr(f"xl/{path}.xml", part.replace(*change) if change else part)
    return data.getvalue()


BOOK = workbook()


def run(*args, body=BOOK, today=TODAY, final=URL):
    reply = body if isinstance(body, Exception) else (body, "application/octet-stream", final)
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]) as fetch:
        data = cli.run(["2026", *args, "--json"], today)
        if fetch.called:
            assert fetch.call_args.kwargs["allowed_hosts"] == {"www.fwc.gov.au"}
        return data


def fixtures():
    query = ["--title", "example"]
    blank = workbook(empty=True)
    assert run(*query, body=blank)["error"]["code"] == 6
    assert run(*query, "--offset", "1", body=blank)["error"]["code"] == 6
    assert run(*query, final=URL.replace("2026", "2025"))["error"]["code"] == 6
    assert run(*query, final=URL + "/")["results"]
    assert run(*query, body=workbook(("A1:H5", "A1:H8"), empty=True))["error"]["code"] == 6
    data = run(*query, "--limit", "2")
    meta = data["meta"]
    assert meta["report_rows"] == meta["total"] == 3 and meta["next_offset"] == 2
    assert meta["latest_data"] == "2026-12-20" and not meta["paging_finished"]
    first, blank = data["results"]
    assert first["operative_date"] == "2026-02-04" and first["expiry_date"] == "2029-06-30"
    assert blank["operative_date"] is None and blank["expiry_date"] is None
    print("[PASS] fixture annual period, date conversion and unknown dates")

    last = run(*query, "--offset", "2")
    row, = last["results"]
    assert row["sheet_row"] == 8 and row["version"] is None and row["expiry_before_operative"]
    assert row["operative_date"] == "2026-10-06" and row["expiry_date"] == "2026-06-30"
    assert last["meta"]["paging_finished"] and last["meta"]["next_offset"] is None
    for term in ("AE000003", "pr000004", "AG2026/0103"):
        assert run("--id", term)["results"] == [row]
    print("[PASS] fixture pagination, all ID types and expiry before operative")

    for args in (["--id", "ae000"], ["--title", " "], ["--title", "missing"], query + ["--offset", "3"],
                 query + ["--limit", "0"], query + ["--id", "AE000001"]):
        assert run(*args)["error"]["code"] == 2
    assert cli.run(["2020", *query], TODAY)["error"]["code"] == 2
    print("[PASS] fixture bad or unknown inputs and offset past end")

    title = "Example Air (Long Haul) Agreement"
    found = run("--title", "Air Long–Haul", body=workbook(("Example Air Agreement", title)))
    assert found["results"][0]["title"] == title
    with patch.dict(SAMPLE, rows=[[name, *r[1:]] for name, r in zip(
            ("Example (NSW)", "Example NSW", "Example (NSW Branch)"), SAMPLE["rows"])]):
        variants = workbook()
    assert run("--title", "(NSW)", body=variants)["meta"]["total"] == 1
    assert run("--title", "(NSW", body=variants)["meta"]["total"] == 2
    assert run("--title", "Example NSW", body=variants)["meta"]["total"] == 3
    for change, missing in [(("46057", "200"), 6), (("B8", "B7"), 8),
                            (("Example Care Agreement", ""), 8), (("AE000003", ""), 8)]:
        damaged = workbook(change)
        partial = run(*query, body=damaged)
        assert [r["sheet_row"] for r in partial["results"]] == [i for i in (6, 7, 8) if i != missing]
        meta = partial["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["report_rows"] == 3
        assert f"row {missing}" in meta["skipped"][0] and "unknown" not in meta["skipped"][0]
        assert run("--title", "Air" if missing == 6 else "Care", body=damaged)["error"]["code"] == 6
        assert run(*query, "--offset", "2", body=damaged)["error"]["code"] == 6
    with patch.dict(SAMPLE, rows=[SAMPLE["rows"][0], [], SAMPLE["rows"][2]]):
        gap = run(*query, body=workbook())
        assert gap["meta"]["skipped"] == ["row 7 (blank)"] and gap["meta"]["total"] == 2
    out, err = io.StringIO(), io.StringIO()
    with patch.object(cli, "run", return_value=gap), redirect_stdout(out), redirect_stderr(err):
        assert cli.main(["2026", *query]) == 0
    assert "AE000003" in out.getvalue() and "Skipped 1 row 7 (blank)" in err.getvalue()
    print("[PASS] fixture parenthesised titles and isolated damaged agreements")
    for change in (("Expiry Date", "Approval Date"), ("A1:H9", "A1:H10"),
                   ("January 2026", "January 2025"), ("2026", "2027")):
        assert run(*query, body=workbook(change))["error"]["code"] == 6, change
    old = run("--title", "Éxample", body=workbook(("20 December", "15 September")))
    assert "45 days" in old["meta"]["warning"] and old["results"]
    for body in (b"", BOOK[:-20]):
        assert run(*query, body=body)["error"]["code"] == 6
    print("[PASS] fixture stale, future, incomplete and changed workbook")

    assert run(*query, body=cli.nzfetch.Blocked("403"))["error"]["code"] == 4
    assert run(*query, body=cli.nzfetch.FetchError("timeout"))["error"]["code"] == 5
    error = run(*query, body=cli.nzfetch.RateLimited("HTTP 429", retry_after="60"))["error"]
    assert error["code"] == 4 and error["retry_after"] == "60"
    print("[PASS] fixture blocked, unavailable and rate limited")


if __name__ == "__main__":
    assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hāwke’s Bay 2026–27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    audit = audit_skill(ROOT)
    print(json.dumps(audit))
    if not audit["ok"]:
        sys.exit(1)
    fixtures()
