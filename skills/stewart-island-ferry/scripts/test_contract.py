#!/usr/bin/env python3
"""Offline timetable and boarding conditions checks."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check_fixture
from contract_test import audit_skill


def invoke(*args, expected=0, page=SAMPLE, failure=None):
    output = io.StringIO()
    with redirect_stdout(output), patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure) as fetch:
        code = cli.main([*args, "--json"])
    data = json.loads(output.getvalue())
    assert code == expected and fetch.call_count == int(expected != 2), data
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert data["error"]["code"] == code and not data["results"]
    return data


def checks():
    check_fixture()
    for port in ("Oban", "Bluff"):
        data = invoke("--port", port.lower())
        assert data["meta"]["total"] == 6 and data["meta"]["returned"] == 3
        assert data["meta"]["latest_data"] == "2024-12-01" and data["meta"]["partial"]
        assert {r["port"] for r in data["results"]} == {port}
    invoke("--port", "Port", expected=2)
    for bad in ("", SAMPLE[:-15], SAMPLE.replace("Oban)", "Unknown)", 1), SAMPLE.replace("1 October", "32 October"),
                SAMPLE.replace("1 December", "1 October"), SAMPLE.replace("Christmas Day", "None"),
                SAMPLE.replace("8:00am", "1:55pm"), SAMPLE.replace("10:00am", "00:00"),
                SAMPLE.replace("check in", "leave"), SAMPLE.replace("From Bluff:", "Wharf:"),
                SAMPLE.replace("<li>9:05am</li>", ""), SAMPLE.replace("Luggage Limit", "Extras"),
                SAMPLE.replace("</body>", '<a rel="next">Next</a></body>')):
        invoke(expected=6, page=bad)
    invoke(expected=4, failure=cli.nzfetch.Blocked("403"))
    invoke(expected=5, failure=cli.nzfetch.FetchError("timeout"))
    limited = invoke(expected=4, failure=cli.nzfetch.RateLimited("429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].append("ports, periods, exceptions, check-in and network failures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
