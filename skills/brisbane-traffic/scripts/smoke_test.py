#!/usr/bin/env python3
"""Exercise Brisbane corridor coverage and counts."""
import io
import json
from datetime import datetime, timezone
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"


def sample(i=1):
    parts = json.loads(SAMPLE.read_text(encoding="utf-8"))
    return [parts[0], parts[i]]


def invoke(data, code=0, args=()):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_json", side_effect=data), patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out):
        clock.now.return_value = datetime(2026, 12, 23, 11, tzinfo=timezone.utc)
        assert cli.main(["--json", *args]) == code, out.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["meta"]["source_url"] == cli.URL and payload["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert payload["results"] == [] and payload["error"]["code"] == code
    return payload


def exercise_fixtures():
    replies = sample()
    replies[1]["total_count"] = 6
    replies[1]["results"].append(sample(2)[1]["results"][0])
    data = invoke(replies, args=["--road", "inner city bypass"])
    east, west = data["results"]
    assert east["site_id"] == 3 and east["weekday_vehicles_per_day"] == 70656
    assert east["start_intersection"] == west["end_intersection"]
    assert west["pm_seconds"] == 435 and west["am_km_h"] == 37.6
    assert data["meta"]["paging_complete"] and data["meta"]["report_month"] == "2026-11"
    data = invoke(sample(2), args=["--month", "2024-01", "--site", "4"])
    row, = data["results"]
    assert row["am_seconds"] == 508 and row["am_vehicles_per_hour"] is None
    assert "months old" in data["meta"]["scope"]
    print("[PASS] fixture route join, units, month boundary, age and NA")
    for args in (["--road", "unknown"], ["--site", "2"], ["--month", "2024-13"], ["--road", ""]):
        invoke(sample(), 2, args)
    invoke([sample()[0], {"total_count": 0, "results": []}], 2, ["--month", "1999-01"])
    invoke(sample(), 6, ["--month", "2024-01"])
    for change in ({"site_id": 999}, {"year": "2100"}, {"avg_weekday_daily_traffic_veh_day": "??"}):
        bad = sample()
        bad[1]["results"][1].update(change)
        invoke(bad, 6)
    for i in (0, 1):
        for action in ("short", "duplicate", "changed"):
            bad = sample()
            rows = bad[i]["results"]
            if action == "short":
                rows.pop()
            elif action == "duplicate":
                rows[1] = rows[0]
            else:
                del rows[0]["site_id"]
            invoke(bad, 6)
    print("[PASS] fixture unknown names, absent month, bad metrics and inconsistent or incomplete reports")
    invoke([cli.nzfetch.Blocked("blocked")], 4)
    invoke([cli.nzfetch.FetchError("unavailable")], 5)
    limited = invoke([sample()[0], cli.nzfetch.RateLimited("HTTP 429", retry_after="120")], 4)
    assert limited["error"]["retry_after"] == "120"
    print("[PASS] fixture blocked, unavailable and rate limited")


def main():
    exercise_fixtures()
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main(["--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print(f"[SKIP] live query exit code {code}: {data['error']['message']}")
        return 0
    assert code == 0, data
    m = data["meta"]
    assert len(data["results"]) == m["report_sites"] > 0
    print("[PASS] live complete corridor report", m["report_sites"], m["report_month"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
