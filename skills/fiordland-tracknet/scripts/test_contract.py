#!/usr/bin/env python3
"""Offline Tracknet timetable tests."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import sample, check_fixture
from contract_test import audit_skill


def invoke(*args, expected=0, page=None, failure=None, now=datetime(2026, 2, 1)):
    output = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(output), \
            patch.object(cli.nzfetch, "fetch_text", return_value=page if page is not None else sample(),
                         side_effect=failure) as fetch:
        clock.now.return_value = now
        code = cli.main([*args, "--json"])
    data = json.loads(output.getvalue())
    assert code == expected and data["meta"]["source_url"] == cli.URL, data
    assert data["meta"]["retrieved_at"].endswith("Z") and fetch.call_count == int(expected != 2)
    if expected:
        assert not data["results"] and data["error"]["code"] == code
    return data


def checks():
    check_fixture()
    assert invoke("--table", "kepler")["meta"]["returned"] == 5
    assert invoke(now=datetime(2025, 10, 31))["meta"]["future_season"]
    assert not invoke(now=datetime(2025, 11, 1))["meta"]["future_season"]
    invoke(now=datetime(2026, 5, 3), expected=6)
    for name in ("", "None", "Te"):
        invoke("--table", name, expected=2)
    page = sample()
    for bad in ("", page[:-10], page.replace("8:15am", "25:00pm"), page.replace("1st", "2nd", 1),
                page.replace("2nd May", "31st April"), page.replace("Kepler Shuttle", "Other"),
                page.replace("On demand only", ""), page.replace("Test stop 1", "Test stop 0"),
                page.replace(" (from Test town)", ""), page.replace("Book Now", "Changed", 1),
                page.replace("</html>", '<a rel="next">Next</a></html>')):
        invoke(expected=6, page=bad)
    invoke(failure=cli.nzfetch.Blocked("403"), expected=4)
    invoke(failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = invoke(failure=cli.nzfetch.RateLimited("429", retry_after="30"), expected=4)
    assert limited["error"]["retry_after"] == "30"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].append("season, table coverage, times, transfer, network failures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
