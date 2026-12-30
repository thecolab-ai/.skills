#!/usr/bin/env python3
"""Exercise the CLI against trimmed public rows and broken downloads."""
import io
import json
import runpy
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE


def check(code, *argv, body=SAMPLE, failure=None, catalogue=cli.CATALOGUE, final=cli.URL, **edits):
    record = dict(url=cli.URL, format="CSV", size=len(body), last_modified="2026-12-09T22:25:17")
    record.update(edits)
    package = {"success": True, "result": {"resources": [record]}}
    out = io.StringIO()
    replies = [(json.dumps(package).encode(), "", catalogue), failure or (body, "", final)]
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies), redirect_stdout(out):
        args = [*argv, "--json"]
        assert cli.main(args) == code, out.getvalue()[:400]
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.URL
    if code:
        assert data["error"]["code"] == code and not data["results"]
    elif data["results"]:
        assert data["meta"]["total"] == 3 and data["meta"]["latest_data"] == "2026-11"
    return data


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("Türkiye") == "turkiye" and not cli.plain(" ’ ")
    for term in ("Paddys Market", "Paddy’s Market"):
        assert check(0, term, body=SAMPLE.replace(b"Central  Station", b"Paddy's-Market"))["results"]
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    # Exercise both smoke labels offline so the runner counts each check.
    central = check(0, "Central")
    with patch.object(cli, "lookup", return_value=central), redirect_stdout(io.StringIO()) as log:
        runpy.run_path(str(Path(__file__).with_name("smoke_test.py")), run_name="__main__")
    assert "[PASS] fixture " in log.getvalue() and "[PASS] live " in log.getvalue()
    check(6, "station", catalogue=cli.CATALOGUE.split("?")[0])
    check(6, "station", final=cli.URL + ".old")
    check(0, "station", catalogue=cli.CATALOGUE.replace("?", "/?"))
    row, = check(0, "CENTRAL  station")["results"]
    assert row["station_type"] == "Metro Shared" and row["entries"] == 2173371 and row["exits"] == 2230266
    row, = check(0, "manly", "--month", "2025-08")["results"]
    assert row["entries"] == 257904 and row["exits"] == 246344
    wharf = SAMPLE.replace(b"Manly Wharf", b'"Circular Quay, No. 3 Wharf"')
    for query in ("Circular Quay Wharf 3", "Circular Quay Wharves", "Circular Quay 3 Wharf"):
        row, = check(0, query, body=wharf)["results"]
        assert row["station"] == "Circular Quay, No. 3 Wharf" and row["entries"] == 345924
    check(2, "Circular Quay Wharf 2", body=wharf)
    # A rejected event cannot make a newer month the default.
    edited = SAMPLE.rstrip() + b"\n2026-12-01 00:00:00.000,Broken Station,Train,Board,1"
    assert check(0, "Manly", body=edited)["meta"]["skipped_count"] == 1
    check(6, "Manly", "--month", "2026-12", body=edited)
    # A recognizable second Entry with a lost or extra column makes the count ambiguous.
    for suffix in (b"", b",99,extra"):
        damaged = b"2026-11-01 00:00:00.000,Manly Wharf,Ferry,Entry" + suffix
        for edited in (SAMPLE.rstrip() + b"\n" + damaged,
                       SAMPLE.replace(b"\n", b"\n" + damaged + b"\n", 1)):
            data = check(0, "Manly", body=edited)
            row, = data["results"]
            assert row["entries"] is None and row["entry_label"] == "unknown"
            assert row["exits"] == 309676 and data["meta"]["skipped_count"] == 1
    for bad in (b"odd,Broken Station", b"2026-99-01 00:00:00.000,Broken Station,Train,Exit,1",
                b"2026-11-01 00:00:00.000,Broken Station,Train,Board,1"):
        edited = SAMPLE.rstrip() + b"\n" + bad
        data = check(0, "Manly", body=edited)
        assert data["results"][0]["entries"] == 345924
        assert data["meta"]["skipped_count"] == 1 and "Broken Station" in data["meta"]["warning"]
        check(6, "Broken", body=edited)
        check(6, "Manly", "--month", "2026-01", body=edited)
    data = check(0, "Central", body=SAMPLE.replace(b"2173371", b"1" * 5000))
    assert data["results"][0]["entry_label"] == "unknown" and data["results"][0]["exits"] == 2230266
    check(2)
    check(2, "absent")
    check(2, "manly", "--month", "2025-8")
    check(2, "manly", "--month", "2025-11")
    check(6, "station", size=len(SAMPLE)+1)
    check(6, "station", last_modified="2999-01-01")
    check(6, "station", format=None)
    for value in (b"", b"N/A"):
        edited = SAMPLE.replace(b"2170194", value)
        assert check(0, "Manly", body=edited)["meta"]["partial"]
        data = check(0, "Central", "--month", "2025-08", body=edited)
        assert "2025-08 Central Station" in data["meta"]["warning"]
        assert data["results"][0]["entry_label"] == "unknown" and data["results"][0]["entries"] is None
        assert data["results"][0]["exits"] == 2234346
    absent = b"\n".join(SAMPLE.splitlines()[:-1])
    check(6, "station", body=absent, size=len(SAMPLE))
    row, = check(0, "UNKNOWN", body=absent)["results"]
    assert row["exit_label"] == "unknown" and row["entry_label"] == "Less than 50"
    header = SAMPLE.splitlines(keepends=True)[0]
    for body in (header, header.rstrip()):
        check(6, "station", body=body)
    check(6, "station", body=header, size=len(SAMPLE))
    for bad in (b"", SAMPLE.replace(b"Station_Type", b"type"),
                SAMPLE.replace(b"Exit,", b"Entry,"),
                SAMPLE.replace(b"2025-08", b"2998-01")):
        check(6, "station", body=bad)
    check(4, "station", failure=cli.nzfetch.Blocked("403"))
    check(5, "station", failure=cli.nzfetch.FetchError("timeout"))
    assert check(4, "station", failure=cli.nzfetch.RateLimited("429", retry_after="15"))["error"]["retry_after"] == "15"
    print(json.dumps(audit))
