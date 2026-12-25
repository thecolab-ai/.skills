#!/usr/bin/env python3
"""Run the CLI audit and hostile XML checks offline."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, NOW, fixture
from contract_test import audit_skill


def run(expected, *args, board=SAMPLE, airport="OOL"):
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(io.StringIO()) as out, \
            patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        clock.now.return_value = NOW
        if isinstance(board, Exception):
            fetch.side_effect = board
        else:
            fetch.side_effect = lambda url, **kw: (board, "application/xml", url)
        assert cli.main(["--airport", airport, *args, "--json"]) == expected, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    assert "XX404" not in out.getvalue() and "Internal" not in out.getvalue()
    if expected:
        assert data["error"]["code"] == expected and not data["results"]
    return data


def checks():
    fixture()
    # A board with no public flights has no notice or count, so it could be a failed export.
    bare = SAMPLE[:SAMPLE.index(b"<flight>")] + b"</flights>"
    for board in (SAMPLE.replace(b"<public>Y</public>", b"<public>N</public>"), bare):
        for args in ((), ("--flight", "xx 20")):
            assert "No verifiable public flights" in run(6, *args, board=board)["error"]["message"]
    full = run(0, "--flight", "xx 20")
    assert full["meta"]["total"] == 2 and not full["meta"]["partial"]
    assert run(0, "--flight", "cd23")["results"] == full["results"][:1]
    assert run(0, "--direction", "departures")["results"] == full["results"][1:]
    townsville = SAMPLE.replace(b"YBCG", b"YBTL").replace(b"Cancelled", b" ")
    row = run(0, airport="tsv", board=townsville)["results"][1]
    assert row["public_message"] is None and row["gate"] == "32"
    run(2, "--flight", "XX404")
    run(2, "--direction", "other")
    run(2, "--flight", " ")
    run(2, airport="XYZ")
    assert "ten minutes old" in run(0, board=SAMPLE.replace(b"23:56", b"23:40"))["meta"]["warning"]
    for bad in (b"", SAMPLE[:-15], SAMPLE.replace(b"23:56", b"25:10"),
                SAMPLE.replace(b"07T23:56", b"08T00:05"), townsville, SAMPLE.replace(b">Y<", b"><"),
                SAMPLE.replace(b"TimeStamp=", b'next="more" TimeStamp='), SAMPLE.replace(b"<flight>", b"<row>")):
        run(6, board=bad)
    for old in (b"23:55", b"00:19", b"AB123", b"AAA"):
        broken = SAMPLE.replace(old, b"?")
        doc = run(0, board=broken)
        assert doc["meta"]["partial"] and doc["meta"]["skipped_count"] == 1
        assert doc["results"] == full["results"][1:]
        run(6, "--direction", "arrivals", board=broken)
    run(4, board=cli.nzfetch.Blocked("403"))
    assert run(4, board=cli.nzfetch.RateLimited("HTTP 429", retry_after="20"))["error"]["retry_after"] == "20"
    run(5, board=cli.nzfetch.FetchError("timeout"))


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    checks()
    report["checks"].append("flight_boards")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
