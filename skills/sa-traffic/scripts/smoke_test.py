#!/usr/bin/env python3
"""Exercise Traffic SA filters and one live road search."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
ARGS = ["--json", "--suburb", "adelaide"]


def sample():
    return json.loads(SAMPLE.read_text(encoding="utf-8"))


def invoke(data, code=0, args=ARGS, count=2):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_json", side_effect=[{"count": count}, data]), redirect_stdout(out):
        assert cli.main(args) == code, out.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["meta"]["source_url"] == cli.URL and payload["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert payload["results"] == [] and payload["error"]["code"] == code
    return payload


def exercise_fixtures():
    data = invoke(sample(), args=ARGS + ["--road", "terrace"])
    first, second = data["results"]
    assert first["speed_limit"] == "25" and first["lanes_closed"] == "None"
    assert second["lanes_closed"] == "One Lane" and second["end"] == "Thu 24 Dec 2026 06:00 AM"
    assert data["meta"]["paging_complete"] and "unknown" in data["meta"]["scope"]
    data = invoke(sample(), args=ARGS + ["--limit", "1"])
    assert data["meta"]["total_matches"] == 2 and data["meta"]["truncated"] and len(data["results"]) == 1
    geo = invoke(sample(), args=ARGS + ["--format", "geojson", "--bbox", "138.62,-35,139,-34"])
    point, = geo["features"]
    assert point["geometry"]["coordinates"] == first["point"] and point["properties"] == first
    print("[PASS] fixture speed, lane labels, wall times, bounding box, GeoJSON and limit")
    older = sample()
    older["features"][0]["attributes"].update(START_DATE_STRING="Sun 01 Jan 2006 10:00 AM",
                                             END_DATE_STRING=None, SPEED_LIMIT=None)
    data = invoke(older)
    assert data["results"][0]["speed_limit"] is None and "unknown" in data["meta"]["scope"]
    assert "O''CONNELL" in cli.arguments(["--road", "O'Connell"])[1]
    for args in (["--json"], ARGS + ["--road", "%"], ARGS + ["--limit", "0"], ARGS + ["--bbox", "0,0,1,1"]):
        invoke(sample(), 2, args)
    invoke(sample(), 2, ["--road", "Unknown", "--json"], 0)
    invoke(sample(), 2, count=1001)
    invoke(sample(), 6, count=3)
    invoke(sample(), 6, ARGS + ["--road", "North"])
    for change in ({"features": []}, {"features": sample()["features"][:1] * 2},
                   {"error": {}}, {"exceededTransferLimit": True}, {"spatialReference": {"wkid": 3857}}):
        invoke(sample() | change, 6)
    for key in ("START_DATE_STRING", "LOCAL_ROAD", "SPEED_LIMIT"):
        bad = sample()
        del bad["features"][1]["attributes"][key]
        invoke(bad, 6)
    print("[PASS] fixture old and incomplete records, invalid filters, count drift, truncation and schema")
    invoke(cli.nzfetch.Blocked("blocked"), 4)
    invoke(cli.nzfetch.FetchError("unavailable"), 5)
    limited = invoke(cli.nzfetch.RateLimited("HTTP 429", retry_after="120"), 4)
    assert limited["error"]["retry_after"] == "120"
    print("[PASS] fixture blocked, unavailable and rate limited")


def main():
    exercise_fixtures()
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main(["--road", "South Road", "--limit", "1", "--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print(f"[SKIP] live query exit code {code}: {data['error']['message']}")
        return 0
    assert code == 0, data
    row, = data["results"]
    assert row["start"] and "south road" in row["road"].lower() and data["meta"]["paging_complete"]
    print("[PASS] live road and start time with verified count")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
