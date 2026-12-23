#!/usr/bin/env python3
"""Offline calendar extraction, filters and failures."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
import smoke_test
from contract_test import audit_skill


def invoke(*args, expected=0, page=None, failure=None):
    output = io.StringIO()
    with patch.object(cli, "datetime") as clock, redirect_stdout(output), \
            patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure):
        clock.now.return_value = datetime(2027, 1, 21, 12, tzinfo=cli.NZ)
        code = cli.main(["events", *args, "--json"])
    data = json.loads(output.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def check_calendar():
    smoke_test.check_fixture()
    page = smoke_test.SAMPLE.read_text()
    meta = invoke(page=page)["meta"]
    assert meta["total_events"] == 1 and meta["total_sessions"] == 2
    data = invoke("--venue", "Sample Hall", "--date", "2027-01-22", page=page)
    assert data["meta"]["matched_sessions"] == 1 and data["results"][0]["start"] == "7.05pm"
    assert not invoke("--date", "2027-02-01", page=page)["results"]
    invoke("--venue", "hall", expected=2, page=page)
    invoke("--date", "2026-01-01", expected=2, page=page)
    invoke("--date", "2027-02-30", expected=2, page=page)
    for broken in ("", "<html>maintenance</html>", page.replace("2027-", "2024-"),
                   page.replace("startTime", "gatesTime"), page.replace("eventStatus", "state"),
                   page.replace("2027-01-22", "invalid"), page.replace("</html>", ""),
                   page.replace("sample", "extra", 1), page.replace("featuredEvent", "next"),
                   page.replace("</main>", '<a rel="next">More</a></main>')):
        invoke(expected=6, page=broken)
    invoke(failure=cli.nzfetch.Blocked("HTTP 403"), expected=4)
    invoke(failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = invoke(failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="120"), expected=4)
    assert limited["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_calendar()
        report["checks"].append("Dunedin event dates, venue filters, incomplete calendars and outages")
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
