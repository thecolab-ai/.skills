#!/usr/bin/env python3
"""Offline log, provenance and error checks."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
import smoke_test
from contract_test import audit_skill


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 23, tzinfo=tz)


def invoke(argv, body="", failure=None, expected=0):
    out = io.StringIO()
    with patch.object(cli, "datetime", Clock), redirect_stdout(out), patch.object(
            cli.nzfetch, "fetch_text", return_value=body, side_effect=failure):
        code = cli.main(["search", *argv, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_log():
    smoke_test.check_fixture()
    text = smoke_test.SAMPLE.read_text(encoding="utf-8")
    args = []
    result = invoke(["--limit", "1", "--offset", "1"], text)
    assert result["meta"]["total"] == 3 and result["meta"]["next_offset"] == 2
    assert result["results"][0]["foi_number"] == "4537"
    assert result["meta"]["latest_data"] == "2026-12-18"
    assert invoke(["imf", "--year", "2012"], text)["results"][0]["warnings"]
    assert invoke(["--offset", "4"], text)["meta"]["warnings"]
    assert invoke(["unmatched"], text)["meta"]["matched"] == 0
    assert invoke(args, text.replace("2026", "2020"))["meta"]["warnings"]
    mismatch = text.replace(">4537 ", ">4587 ")
    rows = invoke(["--number", "4587"], mismatch)["results"]
    assert len(rows) == 2 and len(rows[1]["warnings"]) == 2
    for bad in (["--year", "unknown"], ["--year", "2999"], ["--number", " "],
                ["--limit", "0"], ["--offset", "-1"], ["--limit", "101"]):
        invoke(bad, expected=2)
    for malformed in ("", text[:-12], text.replace("FOI number", "No."),
                      text.replace("18 December", "10 December"), text.replace("<tr>", "<tr new>"),
                      text.replace("2026", "2999"), text.replace("2012", "2013"),
                      text.replace("/foi/imf", "//elsewhere/imf"), text.replace("/4537", "/4587"),
                      text.replace("</html>", '<a rel="next">Next</a></html>')):
        invoke(args, malformed, expected=6)
    invoke(args, failure=cli.nzfetch.Blocked("403"), expected=4)
    invoke(args, failure=cli.nzfetch.FetchError("unavailable"), expected=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="45")
    assert invoke(args, failure=limited, expected=4)["error"]["retry_after"] == "45"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_log()
        report["checks"].append("Disclosure rows, missing and repeated numbers, offsets, stale dates and outages")
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
