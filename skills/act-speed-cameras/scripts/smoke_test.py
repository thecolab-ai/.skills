#!/usr/bin/env python3
"""Exercise ACT camera filters and live register counts."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"


def sample():
    return json.loads(SAMPLE.read_text(encoding="utf-8"))


def invoke(data, code=0, args=()):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_json", side_effect=data), patch.object(cli.time, "sleep"), redirect_stdout(out):
        assert cli.main(["--json", *args]) == code, out.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["meta"]["source_url"] == cli.URL and payload["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert payload["results"] == [] and payload["error"]["code"] == code
    return payload


def exercise_fixtures():
    data = invoke(sample(), args=["--code", "0004"])
    a, b = data["results"]
    assert a["decommissioned_camera_date"] is None and b["decommissioned_camera_date"] == "2001-04-24"
    assert a["location_code"] == b["location_code"] == "0004F" and a["point"] is None
    assert data["meta"]["register_missing_points"] == 3 and data["meta"]["blank_rows"] == 1
    assert data["meta"]["paging_complete"] and data["meta"]["latest_data"].endswith("+00:00")
    data = invoke(sample(), args=["--street", "NORTHCOTT", "--format", "geojson"])
    assert data["features"][0]["geometry"] is None
    data = invoke(sample(), args=["--bbox", "149,-35.3,149.2,-35", "--format", "geojson"])
    point, = data["features"]
    assert point["geometry"]["coordinates"] == [149.08327, -35.19198]
    print("[PASS] fixture repeated codes, retirement date, missing or suspect points and GeoJSON")
    old = sample()
    old[0]["rowsUpdatedAt"] = 1600000000
    data = invoke(old, args=["--type", "mobile", "--limit", "1"])
    assert data["meta"]["total_matches"] == 3 and data["meta"]["truncated"]
    assert data["meta"]["update_older_than_30_days"]
    for args in (["--type", "unknown"], ["--code", "0004F"], ["--street", " "], ["--limit", "0"],
                 ["--bbox", "0,0,1,1"], ["--code", "4"]):
        invoke(sample(), 2, args)
    for change in ({"columns": []}, {"rowsUpdatedAt": 9999999999}, {"id": "other"}):
        invoke([sample()[0] | change, sample()[1]], 6)
    for rows in ([], sample()[1][:-1], sample()[1] * 1000):
        invoke([sample()[0], rows], 6)
    changed = sample()
    del changed[1][1]["decommissioned_camera_date"]
    invoke(changed, 6)
    print("[PASS] fixture old data, limits, unknown names, truncated rows and missing output fields")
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
    assert row["camera_type"] and m["total_matches"] + m["blank_rows"] == m["source_count"]
    print("[PASS] live camera register counts", m["total_matches"], m["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
