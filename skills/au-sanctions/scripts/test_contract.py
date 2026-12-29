#!/usr/bin/env python3
"""Exercise the XLSX parser with a reduced DFAT name list."""
from datetime import datetime, timezone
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
NOW = datetime(2026, 12, 26, tzinfo=timezone.utc)
IMO = ["--imo", "8909575"]


def book(*, change=None, stamp=SAMPLE["modified"], heading="Reference", height=5, epoch="0"):
    stream = io.BytesIO()
    strings = []
    rows = []
    first = dict(zip(cli.COLUMNS, SAMPLE["headers"]))
    first["A"] = heading
    for n, fields in enumerate([first] + SAMPLE["rows"], 1):
        cells = []
        for col, value in fields.items():
            value = (change or {}).get(col + str(n), value)
            if value is None:
                continue
            if n > 1 and col in "PQRS":
                kind = ' t="b"'
            elif n > 1 and (col in "LN" or col == "A" and value.isdigit()):
                kind = ""
            else:
                strings.append(escape(value))
                value, kind = len(strings)-1, ' t="s"'
            cells.append(f'<c r="{col}{n}"{kind}><v>{value}</v></c>')
        rows.append(f'<row r="{n}">{"".join(cells)}</row>')
    with zipfile.ZipFile(stream, "w") as archive:
        archive.writestr("docProps/core.xml", f"<core><modified>{stamp}</modified></core>")
        archive.writestr("xl/workbook.xml", f'<workbook><workbookPr date1904="{epoch}"/><sheets><sheet/></sheets></workbook>')
        archive.writestr("xl/sharedStrings.xml", "<sst>" + "".join(f"<si><t>{s}</t></si>" for s in strings) + "</sst>")
        archive.writestr("xl/worksheets/sheet1.xml", f'<worksheet><dimension ref="A1:S{height}"/>'
                         f'<sheetData>{"".join(rows)}</sheetData></worksheet>')
    return stream.getvalue()


def run(args=IMO, data=None, final=cli.URL):
    if data is None:
        data = book()
    response = data if isinstance(data, Exception) else (data, "application/octet-stream", final)
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[response]) as fetch:
        result = cli.run([*args, "--json"], NOW)
        if fetch.called:
            assert fetch.call_args.kwargs["allowed_hosts"] == {"www.dfat.gov.au"}
        return result


def fixtures():
    with patch.dict(SAMPLE, rows=[]):
        empty = run(data=book(height=1))
        assert empty["results"] == [] and empty["error"]["code"] == 6
        assert run(data=book())["error"]["code"] == 6
    assert run(final=cli.URL.replace(".xlsx", "-old.xlsx"))["error"]["code"] == 6
    rows = run(final=cli.URL + "#download")["results"]
    assert [r["reference"] for r in rows] == ["8834", "8834a", "8834b"]
    assert rows[-1]["control_date"] == "2026-08-28" and rows[0]["measures"]["maritime_restriction"] is False
    assert run(["--imo", "IMO 8909575"])["results"] == rows
    assert run(["--imo", "imo–8909575"])["results"] == rows
    with patch.dict(SAMPLE["rows"][1], K="Listed in June", O="Example designation"):
        ship = run()["results"][0]
        assert ship["listing_information"] == "Listed in June"
        assert ship["instrument_of_designation"] == "Example designation"
        assert run()["results"][1]["listing_information"] is None
    assert run(["--name", "blue  nouvelle"])["results"] == rows[1:2]
    assert run(["--reference", "8834A"])["results"] == rows[1:2]
    assert rows[1]["primary_name"] == "CHONG BONG" and rows[1]["alias_strength"] == "Strong"
    print("[PASS] fixture primary, alias and vessel lookups")

    first = run(IMO + ["--limit", "2"])
    assert first["meta"]["latest_data"] == SAMPLE["modified"] and first["meta"]["next_offset"] == 2
    last = run(IMO + ["--limit", "2", "--offset", "2"])
    assert last["meta"]["paging_finished"] and last["results"] == rows[2:]
    varied = run(data=book(change={"Q5": "1"}))["results"]
    assert all(r["measures_vary_within_listing"] for r in varied)
    assert [r["measures"]["travel_ban"] for r in varied] == [False, False, True]
    empty = run(["--reference", "8834"], book(change={"L3": None, "L4": None, "L5": None}))
    assert empty["results"][0]["imo"] is None
    print("[PASS] fixture pagination, divergent measures and missing IMO")

    for args in (["--name", " "], ["--name", "unknown"], ["--reference", "9-a"], ["--imo", "1234"],
                 IMO + ["--limit", "0"], IMO + ["--offset", "3"], ["--reference", "999"]):
        assert run(args)["error"]["code"] == 2
    print("[PASS] fixture unmatched and invalid input")

    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(book(), "", cli.URL)):
        aged = cli.run(IMO, datetime(2027, 1, 31, tzinfo=timezone.utc))
        assert aged["results"] and "over 31 days" in aged["meta"]["warning"]
    old = book(stamp="2026-12-21T01:39:32Z")
    for args in (IMO, ["--name", "unknown"]):
        result = run(args, old)
        assert not result["results"] and result["error"]["code"] == 6
        assert "superseded" in result["error"]["message"]
    print("[PASS] fixture superseded download rejected before filtering")

    for change in ({"A4": "999a"}, {"D4": "Primary Name"}, {"P4": None}, {"N4": "60000"}):
        partial = run(data=book(change=change))
        assert [r["reference"] for r in partial["results"]] == ["8834", "8834b"]
        assert partial["meta"]["source_rows"] == 4 and partial["meta"]["skipped"] == 1
        assert partial["meta"]["partial"] and "row 4" in partial["meta"]["skipped_rows"][0]
        assert change.get("A4", "8834a") in partial["meta"]["skipped_rows"][0]
        assert all(r["measures_vary_within_listing"] is None for r in partial["results"])
        assert run(["--reference", "8834a"], book(change=change))["error"]["code"] == 6
    assert run(data=book(change={"N2": "60000"}))["meta"]["skipped"] == 1
    differing = run(data=book(change={"Q5": "1", "P4": None}))
    assert all(r["measures_vary_within_listing"] is True for r in differing["results"])
    duplicate = run(data=book(change={"A4": "8834b"}))
    assert duplicate["meta"]["skipped"] == 2 and len(duplicate["results"]) == 1
    # A duplicate identifier is still ambiguous when one row has a bad measure.
    for bad in ("P4", "P5"):
        malformed = book(change={"A4": "8834b", bad: None})
        result = run(data=malformed)
        assert [r["reference"] for r in result["results"]] == ["8834"]
        assert result["meta"]["skipped"] == 2 and result["meta"]["source_rows"] == 4
        assert run(["--reference", "8834b"], malformed)["error"]["code"] == 6
    ambiguous = book(change={"A4": "8834", "P4": None})
    assert run(data=ambiguous)["error"]["code"] == 6
    assert run(["--reference", "6771"], ambiguous)["meta"]["skipped"] == 3
    assert run(["--imo", "-8909575"])["error"]["code"] == 2
    for change in ({"A3": "6771"}, {"Q3": "2"}, {"B3": ""}, {"L3": "123"}):
        assert run(data=book(change=change))["error"]["code"] == 6
    good = run(["--name", "Sberbank"], book(change={"B3": ""}))
    assert good["meta"]["skipped"] == 3 and good["results"][0]["reference"] == "6771"
    for bad in (b"", book()[:-20], book(heading="Title"), book(height=6), book(epoch="1"),
                book(stamp="2026-10-01T10:00:00Z"), book(stamp="2027-01-01T00:00:00Z")):
        assert run(data=bad)["error"]["code"] == 6
    print("[PASS] fixture duplicate, orphan, stale, malformed and incomplete rows")

    assert run(data=cli.nzfetch.Blocked("403"))["error"]["code"] == 4
    assert run(data=cli.nzfetch.FetchError("timeout"))["error"]["code"] == 5
    error = run(data=cli.nzfetch.RateLimited("HTTP 429", retry_after="45"))["error"]
    assert error["code"] == 4 and error["retry_after"] == "45"
    print("[PASS] fixture blocked, unavailable and rate limited requests")


if __name__ == "__main__":
    import cli
    assert cli.plain("Hawke’s  Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    audit = audit_skill(ROOT)
    print(json.dumps(audit))
    if not audit["ok"]:
        sys.exit(1)
    fixtures()
