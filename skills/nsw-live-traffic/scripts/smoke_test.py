#!/usr/bin/env python3
"""Check real trimmed feed records offline, then one live snapshot."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"


def sample(layer="incident"):
    return json.loads((FIXTURES / f"{layer}.json").read_text(encoding="utf-8"))


def invoke(argv, source, code=0):
    out = io.StringIO()
    now = datetime.fromtimestamp(1798021533, timezone.utc)
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(
            cli.nzfetch, "fetch_json", return_value=source,
            side_effect=source if isinstance(source, Exception) else None) as fetch, redirect_stdout(out):
        clock.now.return_value = now
        assert cli.main(argv) == code, out.getvalue()
        assert fetch.call_count <= 1
    payload = json.loads(out.getvalue())
    assert payload["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert payload["results"] == [] and payload["error"]["code"] == code
    return payload


def exercise_fixtures():
    args = ["incidents", "--json"]
    result = invoke([*args, "--limit", "1"], sample())
    meta = result["meta"]
    assert meta["feed_count"] == 3 and meta["ended_excluded"] == 1
    assert meta["total_matches"] == 2 and meta["truncated"] and meta["paging_complete"]
    assert meta["latest_data"] == "2026-12-23T10:25:32Z"
    assert meta["source_url"].endswith("/incident.json") and meta["publisher"] == "Transport for NSW"
    assert result["results"][0]["id"] == 299003
    print("[PASS] fixture ordering, ended exclusions, source time and limit")
    geo = invoke(["incidents", "--format", "geojson", "--road", "pacific", "--suburb",
                  "COOPERNOOK", "--bbox", "152,-32,153,-31"], sample())
    assert len(geo["features"]) == 1
    point = geo["features"][0]
    assert point["geometry"]["coordinates"] == [152.6390807, -31.8070322]
    assert point["properties"]["roads"][0]["impactedLanes"][0]["closedLanes"] == "1"
    print("[PASS] fixture road, suburb, point bounds and lane details")
    works = invoke(["roadworks", "--json"], sample("roadwork"))["results"]
    assert works[0]["id"] == 279780 and works[0]["start_utc"] == "2027-01-11T08:00:00Z"
    assert works[0]["periods"][0]["startTime"] == "8:00pm" and not works[0]["impactingNetwork"]
    assert works[1]["id"] == 255926 and "end_utc" not in works[1]
    print("[PASS] fixture future periods and withheld end")
    for option in (["--road", "Missing Road"], ["--suburb", " "], ["--limit", "0"],
                   ["--bbox", "nan,-32,153,-31"], ["--bbox", "0,0,1,1"]):
        invoke(args + option, sample(), 2)
    for change in ({"features": []}, {"lastPublished": 1798020000000}, {"lastPublished": 1798029999000},
                   {"next": "page2"}, {"totalFeatures": 4}, {"features": sample()["features"] * 2},
                   {"layerName": "Roadwork"}):
        invoke(args, sample() | change, 6)
    broken = sample()
    del broken["features"][0]["properties"]["roads"][0]["mainStreet"]
    invoke(args, broken, 6)
    invoke(args, cli.nzfetch.UnexpectedReply("invalid JSON"), 6)
    print("[PASS] fixture invalid searches, missing fields, stale, empty or incomplete feeds")
    invoke(args, cli.nzfetch.Blocked("blocked"), 4)
    invoke(args, cli.nzfetch.FetchError("unavailable"), 5)
    limited = invoke(args, cli.nzfetch.RateLimited("HTTP 429", retry_after="120"), 4)
    assert limited["error"]["retry_after"] == "120"
    print("[PASS] fixture blocking, outages and rate limits")


def main():
    exercise_fixtures()
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main(["incidents", "--limit", "1", "--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print(f"[SKIP] live incidents exit code {code}: {data['error']['message']}")
        return 0
    assert code == 0, data
    assert len(data["results"]) == 1 and data["results"][0]["ended"] is False
    assert data["meta"]["latest_data"] and data["meta"]["total_matches"] >= 1
    print("[PASS] live incident snapshot has a publication time and non-ended event")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
