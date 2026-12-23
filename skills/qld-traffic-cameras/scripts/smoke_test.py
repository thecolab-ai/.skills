#!/usr/bin/env python3
"""Exercise QLD webcam filters and directory counts."""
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
    data = invoke(sample(), args=["--search", "bruce highway", "--limit", "1"])
    first, = data["results"]
    assert first["title"] == "Gympie" and first["direction"] == "NorthWest" and first["view"].endswith("North")
    assert data["meta"]["total_matches"] == 2 and data["meta"]["truncated"]
    assert data["meta"]["paging_complete"] and "capture time unknown" in data["meta"]["scope"]
    data = invoke(sample(), args=["--region", "south coast", "--postcode", "4217", "--format", "geojson",
                                  "--bbox", "153.35,-28.1,153.5,-28"])
    feature, = data["features"]
    assert feature["geometry"]["coordinates"] == [153.4118042, -28.0112896]
    assert feature["properties"]["id"] == "3" and feature["properties"]["href"].endswith(".jpg")
    print("[PASS] fixture view and direction labels, local filters, GeoJSON and limits")
    for args in (["--search", "unknown"], ["--postcode", "1234"], ["--region", " "],
                 ["--bbox", "0,0,1,1"], ["--postcode", "12"], ["--limit", "0"]):
        invoke(sample(), 2, args)
    for change in ({"data_processed": "2020-12-01T10:00:00Z"}, {"license": None}, {"records_count": 5}):
        bad = sample()
        bad[0]["metas"]["default"].update(change)
        invoke(bad, 6)
    for change in ({"direction": None}, {"href": "https://example.org/cam.jpg"}, {"id": "1"},
                   {"dataset_published_date": "2026-12-23T09:00:00Z"}, {"geo_point_2d": {}}):
        bad = sample()
        bad[1][1].update(change)
        invoke(bad, 6)
    invoke([sample()[0], []], 6)
    invoke([sample()[0], sample()[1][:-1]], 6)
    print("[PASS] fixture unknown filters, stale or mixed snapshots, unsafe links, missing fields and short export")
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
    assert row["href"].endswith(".jpg") and m["total_matches"] == m["source_count"]
    print("[PASS] live webcam count", m["total_matches"], m["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
