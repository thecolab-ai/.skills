#!/usr/bin/env python3
"""Exercise Brisbane meter schedules and counts."""
import io
import json
from datetime import datetime, timezone
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"


def sample():
    return json.loads(SAMPLE.read_text(encoding="utf-8"))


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
    data = invoke(sample(), args=["--street", "Adelaide St", "--suburb", "BRISBANE CITY", "--limit", "1"])
    row, = data["results"]
    assert row["meter_no"] == "4143" and row["tar_rate_weekday"] == 3.7 and row["tar_rate_ah_we"] is None
    assert row["restrictions"] == "LOADING ZONE 5AM-7PM MON-FRI"
    assert data["meta"]["total_matches"] == 2 and data["meta"]["truncated"]
    data = invoke(sample(), args=["--meter", "4178"])
    row, = data["results"]
    assert row["max_stay_hrs"] == "4P-12P" and row["max_cap_chg"] == "18.25/14.25"
    assert row["tar_rate_ah_we"] == 2.55 and row["loc_desc"] is None
    data = invoke(sample(), args=["--zone", "4000891", "--format", "geojson",
                                  "--bbox", "153.028,-27.465,153.029,-27.464"])
    feature, = data["features"]
    assert feature["geometry"]["coordinates"] == [153.028082, -27.464645] and feature["id"] == "4100"
    print("[PASS] fixture loading zone, missing rates, split stay and cap, mobile zone and GeoJSON")
    for args in (["--street", "Ann"], ["--meter", "1234"], ["--zone", "123"], ["--suburb", "No such suburb"],
                 ["--bbox", "0,0,1,1"], ["--limit", "0"]):
        invoke(sample(), 2, args)
    old = sample()
    old[0]["metas"]["default"]["data_processed"] = "2024-01-01T10:00:00Z"
    assert "over 30 days" in invoke(old)["meta"]["scope"]
    for change in ({"tar_rate_weekday": -1}, {"mc_rate": "?"}, {"latitude": 90}, {"operational_day": None}):
        bad = sample()
        bad[1][1].update(change)
        invoke(bad, 6)
    bad = sample()
    del bad[1][0]["restrictions"]
    invoke(bad, 6)
    invoke([sample()[0], []], 6)
    invoke([sample()[0], sample()[1][:-1]], 6)
    invoke([sample()[0], sample()[1][:2] * 2], 6)
    print("[PASS] fixture unknown filters, stale data, invalid fields, duplicate and short export")
    invoke([cli.nzfetch.Blocked("blocked")], 4)
    invoke([cli.nzfetch.FetchError("unavailable")], 5)
    limited = invoke([sample()[0], cli.nzfetch.RateLimited("HTTP 429", retry_after="120")], 4)
    assert limited["error"]["retry_after"] == "120"
    print("[PASS] fixture blocked, unavailable and rate limited")


def main():
    exercise_fixtures()
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main(["--limit", "1", "--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print(f"[SKIP] live query exit code {code}: {data['error']['message']}")
        return 0
    assert code == 0, data
    row, = data["results"]
    m = data["meta"]
    assert row["meter_no"].isdigit() and m["total_matches"] == m["source_count"]
    print("[PASS] live meter count", m["total_matches"], m["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
