#!/usr/bin/env python3
"""Exercise Brisbane bikeway joins and counts."""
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
    data = invoke(sample(), args=["--site", "a032"])
    r, = data["results"]
    assert r["counts"] == {"cyclist": 966, "pedestrian": 6856, "scooter": 727}
    assert data["meta"]["latest_data"] == "2025-12-31" and data["meta"]["directory_only"] == 1
    data = invoke(sample(), args=["--format", "geojson", "--bbox", "153.031,-27.473,153.032,-27.472"])
    feature, = data["features"]
    assert feature["geometry"]["coordinates"] == [153.0318479, -27.47237722]
    historical = sample()
    historical[2]["results"].pop(0)
    historical[2]["total_count"] = 1
    data = invoke(historical, args=["--date", "2024-02-29", "--place", "go between"])
    east, west = data["results"]
    assert east["counts"] == {"pedestrian": 710} and west["counts"] == {"cyclist": 968}
    zero = sample()
    zero[2]["results"][0]["a003_cyclist"] = 0
    data = invoke(zero, args=["--site", "A003"])
    assert data["results"][0]["counts"] == {"cyclist": 0, "pedestrian": None}
    assert data["meta"]["missing_values"] == 1
    print("[PASS] fixture site labels, separate mode columns, zero vs missing, GeoJSON and leap day")
    for args in (["--date", "2025-02-29"], ["--site", "A015"], ["--place", "unknown"], ["--bbox", "0,0,1,1"]):
        invoke(sample(), 2, args)
    invoke(sample()[:2] + [dict(total_count=0, results=[])], 2, ["--date", "2005-01-01"])
    for change in ({"date": "2099-12-31"}, {"date": "2024-02-29"}, {"a003_cyclist": -1}):
        bad = sample()
        bad[2]["results"][0].update(change)
        invoke(bad, 6)
    bad = sample()
    del bad[2]["results"][0]["a032_scooter"]
    invoke(bad, 6)
    bad = sample()
    bad[1]["total_count"] += 1
    invoke(bad, 6)
    bad = sample()
    bad[2]["results"].pop()
    invoke(bad, 6)
    print("[PASS] fixture invalid dates, unknown counters, missing columns and incomplete pages")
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
    rows = data["results"]
    m = data["meta"]
    assert len(rows) == m["counters_in_table"] > 0
    print("[PASS] live bikeway count", m["total_matches"], m["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
