#!/usr/bin/env python3
"""Check NSW Health response handling offline and one live department."""
import json
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli


def check_fixtures():
    source = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    search, outage, details = json.loads(source.read_text())
    current = datetime(2026, 12, 23, 11, 17, tzinfo=timezone.utc)

    def lookup(first=search, notice=outage, last=details, query="Westmead"):
        with patch.object(cli, "fetch", side_effect=[first, notice, last]), patch.object(cli, "now", return_value=current):
            return cli.run([query, "--json"])

    result = lookup()
    assert result["meta"]["latest_data"] == "2026-12-23T22:10:01+11:00"
    assert result["results"][0]["waiting_after_triage"] == 5
    for first in (search * 2, [dict(search[0], isReportingOnline="False")]):
        assert lookup(first)["error"]["code"] == 2
    assert lookup(query="Unknown")["error"]["code"] == 6
    for notice in ({"d": {"results": [{}]}}, {"d": {"results": [], "__next": "more"}}):
        assert lookup(notice=notice)["error"]["code"] == 6
    row = details["waitingDetails"][0]
    for wait in ([], [row, row], [{}], [dict(row, waitCount=-1)], [dict(row, waitCount=101)],
                 [dict(row, facilityIdentifier="other")]):
        assert lookup(last=dict(details, waitingDetails=wait))["error"]["code"] == 6
    assert lookup(cli.nzfetch.Blocked("403"))["error"]["code"] == 4
    limited = lookup(cli.nzfetch.RateLimited("429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"


if __name__ == "__main__":
    check_fixtures()
    live = cli.run(["Liverpool Hospital"])
    if live.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live network error:", live["error"]["message"])
        raise SystemExit(0)
    assert live["results"] and live["results"][0]["hospital"] == "Liverpool Hospital", live
    print("PASS", live["results"][0])
