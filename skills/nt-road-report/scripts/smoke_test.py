#!/usr/bin/env python3
"""Check obstruction parser fixtures and one unfiltered live feed."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"


def sample():
    return json.loads(SAMPLE.read_text(encoding="utf-8"))


def invoke(argv, source, code=0):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(
            cli.nzfetch, "fetch_json", return_value=source,
            side_effect=source if isinstance(source, Exception) else None), redirect_stdout(out):
        clock.now.return_value = datetime(2026, 12, 23, 19, tzinfo=cli.ACST)
        assert cli.main(argv) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def exercise_fixtures():
    args = ["--json"]
    data = invoke([*args, "--road", "MARRAKAI"], sample())
    current, older = data["results"]
    assert current["restrictionType"] == "Road Closed" and older["restrictionType"] == "With Caution"
    assert current["date_to"] is None and current["updated"] == "2026-12-23T09:02:02+09:30"
    assert not current["update_older_than_24h"] and older["update_older_than_24h"]
    assert data["meta"]["latest_data"] == current["updated"] and "unknown" in data["meta"]["scope"]
    limited = invoke([*args, "--limit", "1"], sample())
    assert limited["meta"]["total_matches"] == 2 and limited["meta"]["truncated"]
    assert len(limited["results"]) == 1 and limited["meta"]["paging_complete"]
    print("[PASS] fixture different restrictions on one road, ages, offset and limit")
    geo = ["--format", "geojson"]
    data = invoke([*geo, "--bbox", "131.27,-12.92,131.28,-12.91"], sample())
    feature, = data["features"]
    assert feature["geometry"]["type"] == "MultiPoint"
    assert feature["geometry"]["coordinates"][1] == [131.2747369865, -12.9166415207]
    single = sample()
    row = single["response"][1]
    row["endPoint"] = row["startPoint"]
    data = invoke([*geo, "--restriction", "road closed"], single)
    assert data["features"][0]["geometry"]["type"] == "Point"
    print("[PASS] fixture endpoint order, second endpoint in box and exact restriction")
    for option in (["--road", "unknown"], ["--restriction", "closed"], ["--limit", "0"],
                   ["--bbox", "0,0,1,1"], ["--bbox", "nan,-20,130,-15"]):
        invoke(args + option, sample(), 2)
    for change in ({"response": []}, {"response": sample()["response"] * 2}, {"success": False},
                   {"total": 5}, {"nextPage": 2}):
        invoke(args, sample() | change, 6)
    for key, value in (("startPoint", [131, -12]), ("dateFrom", ""), ("dateLastUpdated", "2099-01-01 01:00:00"),
                       ("status", "UNKNOWN"), ("restrictionType", None), ("locationComment", "")):
        bad = sample()
        bad["response"][0][key] = value
        invoke(args, bad, 6)
    invoke(args, cli.nzfetch.UnexpectedReply("invalid JSON"), 6)
    print("[PASS] fixture unknown searches, missing fields, unexpected pagination and invalid dates")
    invoke(args, cli.nzfetch.Blocked("blocked"), 4)
    invoke(args, cli.nzfetch.FetchError("unavailable"), 5)
    limited = invoke(args, cli.nzfetch.RateLimited("HTTP 429", retry_after="120"), 4)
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
    assert row["updated"] == data["meta"]["latest_data"] and row["roadName"] and row["restrictionType"]
    print("[PASS] live dated obstruction with a road and restriction")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
