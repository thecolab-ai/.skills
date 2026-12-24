#!/usr/bin/env python3
"""Check suggestion limits, notice status, date handling and live lookup."""
import argparse
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli


def exercise_fixtures():
    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    first, second = sample["items"]

    def run(code, *args, data=sample, error=None):
        output = io.StringIO()
        with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(output), \
                patch.object(cli.nzfetch, "fetch_json", side_effect=error, return_value=data):
            clock.now.return_value = datetime(2026, 12, 23, 1, tzinfo=timezone.utc)
            assert cli.main(args) == code, output.getvalue()
        result = json.loads(output.getvalue())
        assert result["meta"]["retrieved_at"].endswith("Z") and result["meta"]["source_url"].startswith(cli.API)
        if code:
            assert not result["results"] and result["error"]["code"] == code
        return result

    search = ("--search", "Test Road", "--json")
    result = run(0, *search)
    meta = result["meta"]
    assert meta["partial"] and meta["total"] is None and not meta["paging_complete"]
    assert meta["latest_data"] == second["data"]["updated"] and "term=Test+Road" in meta["source_url"]
    a, b = result["results"]
    assert a["status"] == "Resolved" and a["past_end"] and a["update_over_24h_old"]
    assert a["start_victoria"] == "2026-05-02T00:00:00+10:00" and a["end_victoria"].endswith("+11:00")
    assert a["description"] == "Weekdays & weekends Overnight"
    assert b["end"] is b["past_end"] is None and not b["update_over_24h_old"]
    exact = run(0, "--id", "EX-1", "--format=json", data=dict(sample, items=[first]))
    assert exact["meta"]["paging_complete"] and exact["meta"]["total"] == 1
    feature, = run(0, "--search", "test", "--bbox", "144,-38,145,-37", "--format", "geojson")["features"]
    assert feature["geometry"]["coordinates"] == [144, -38]
    brief = dict(second, data=second["data"].copy())
    del brief["data"]["description"]
    ramp = dict(first, data=dict(first["data"], location=[0, 0]))
    mixed = dict(sample, items=[ramp, brief])
    result = run(0, *search, data=mixed)
    assert result["meta"]["skipped_count"] == 0 and result["meta"]["returned"] == 2
    assert result["results"][1]["description"] is None
    exact = run(0, "--id", "EX-2", "--json", data=dict(sample, items=[brief]))
    assert exact["results"][0]["description"] is None
    exact = run(0, "--id", "EX-1", "--json", data=dict(sample, items=[ramp]))
    assert exact["results"][0]["longitude"] is exact["results"][0]["latitude"] is None
    features = run(0, "--search", "M80", "--format", "geojson", data=mixed)["features"]
    assert features[0]["geometry"] is None and features[1]["geometry"]["coordinates"] == [144, -38]
    boxed = run(0, *search, "--bbox=-180,-90,180,90", data=mixed)
    assert boxed["meta"]["unlocated"] == ["EX-1"] and boxed["results"] == [result["results"][1]]
    empty = run(2, "--id", "EX-1", "--json", "--bbox=-180,-90,180,90", data=dict(sample, items=[ramp]))
    assert "EX-1" in empty["error"]["message"] and "unknown" in empty["error"]["message"]
    for term in ("M", " M1 "):
        run(2, "--search", term, "--json", error=AssertionError("short search reached network"))
    run(2, "--search", " ", "--format=json")
    run(2, "--id", "bad/id", "--format", "json")
    run(2, *search, data=dict(sample, items=[]))
    run(2, *search, "--bbox", "1,2,3,4")
    run(6, "--id", "EX-2", "--json", data=dict(sample, items=[first]))
    for page in ({}, dict(sample, meta={"next": "cursor"}), dict(sample, items=[first, first]), dict(sample, items=[{}])):
        run(6, *search, data=page)
    for change in (dict(updated="2099-01-01T00:00:00Z"), dict(location=None), dict(location=[False, False]),
                   dict(location=[144, 0]), dict(status="Pending")):
        bad = dict(first, data=dict(first["data"], **change))
        part = run(0, *search, data=dict(sample, items=[bad, second]))
        assert part["meta"]["skipped"] == ["EX-1"] and part["results"] == [b]
    run(4, *search, error=cli.nzfetch.Blocked("403"))
    run(5, *search, error=cli.nzfetch.FetchError("timeout"))
    limited = run(4, *search, error=cli.nzfetch.RateLimited("429", retry_after="15"))
    assert limited["error"]["retry_after"] == "15"


if __name__ == "__main__":
    exercise_fixtures()
    print("[PASS] fixture notice parsing, spatial filters and errors")
    try:
        data = cli.lookup(argparse.Namespace(bbox=None, id=None, search="Monash Freeway", format="json"))
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error", exc)
    else:
        assert data["meta"]["partial"] and data["results"]
        print("[PASS] live", len(data["results"]), "suggestions", data["meta"]["latest_data"])
