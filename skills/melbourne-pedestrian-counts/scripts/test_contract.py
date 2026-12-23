#!/usr/bin/env python3
"""Offline source, error and coverage checks."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check_fixture, fixture, page
from contract_test import run_contract_test


def check_directory():
    rows = SAMPLE["sensors"]
    with patch.object(cli, "PAGE", 2):
        data = fixture("sensors", "walkway", pages=[page(rows[:2], 3), page(rows[2:], 3)])
        assert data["meta"]["paging_complete"] and data["results"][0]["location_id"] == 209
        for second in (page([], 3), page(rows[:1], 3), page(rows[2:], 4)):
            assert fixture("sensors", pages=[page(rows[:2], 3), second])["error"]["code"] == 6
    geo = fixture("sensors", "--bbox", "144.96429485,-37.81101524,145,-37.8", "--format", "geojson")
    assert len(geo["features"]) == 1
    assert geo["features"][0]["geometry"]["coordinates"] == [144.96429485, -37.81101524]
    assert fixture("sensors", "unknown")["error"]["code"] == 2
    assert fixture("sensors", pages=[page([])])["error"]["code"] == 6


def check_readings():
    row = SAMPLE["recent"][0]
    for broken in ([row, row], [dict(row, location_id=9)], [dict(row, sensing_time="10:03")],
                   [dict(row, sensing_datetime="2026-12-22T10:03:00+00:00")],
                   [dict(row, sensing_datetime="2026-12-23T10:06:00+00:00")],
                   [dict(row, total_of_directions=-1)], [{"renamed": 1}]):
        assert fixture("recent", "3", pages=[page(broken)])["error"]["code"] == 6
    assert fixture("recent", "3", pages=[page([])])["error"]["code"] == 2
    for day, partial in (("2026-04-05", True), ("2026-10-04", True), ("2026-12-20", False)):
        rows = [dict(SAMPLE["hourly"][0], sensing_date=day, hourday=i, pedestriancount=0) for i in range(24)]
        result = fixture("hourly", "3", day, pages=[page(rows)])
        assert result["meta"]["partial"] is partial and result["results"][0]["pedestriancount"] == 0
    assert fixture("hourly", "3", "2026-12-19")["error"]["code"] == 6
    for args in (["hourly", "3", "2026-02-29"], ["hourly", "3", "2027-01-01"], ["recent", "-1"],
                 ["sensors", " "], ["sensors", "--bbox", "1,nan,3,4"]):
        assert fixture(*args, pages=[])["error"]["code"] == 2


def check_errors():
    for error, code in ((cli.nzfetch.RateLimited("HTTP 429", retry_after="120"), 4),
                        (cli.nzfetch.Blocked("challenge"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
        out = io.StringIO()
        with patch.object(cli.nzfetch, "fetch_json", side_effect=error), redirect_stdout(out):
            assert cli.main(["sensors", "--json"]) == code
        data = json.loads(out.getvalue())
        assert data["results"] == [] and data["error"]["code"] == code
        if isinstance(error, cli.nzfetch.RateLimited):
            assert data["error"]["retry_after"] == "120"


if __name__ == "__main__":
    check_fixture()
    check_directory()
    check_readings()
    check_errors()
    print("[PASS] Melbourne pedestrian counts, paging, clock changes and source errors")
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
