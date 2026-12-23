#!/usr/bin/env python3
"""Offline meter inventory, map and network checks."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import INFO, SAMPLE, check_fixture, fixture
from contract_test import run_contract_test


def check_bounds():
    first = SAMPLE[0]
    point = first["geo_point_2d"]
    box = f"{point['lon']},{point['lat']},144,-37"
    result = fixture("--bbox", box, "--meter", "DV01", "--payment", "Tap Only")
    assert [r["name"] for r in result["results"]] == ["DV01"]
    for args in (["--bbox", "NaN,-38,144,-37"], ["--bbox", "144,-38,143,-37"],
                 ["--bbox", "0,0,1,1"], ["--payment", "Unknown"], ["--meter", " "],
                 ["--payment", "Tap Only", "--meter", "DW07"], ["--meter", "DV0"]):
        data = fixture(*args, "--format", "geojson")
        assert data["error"]["code"] == 2 and data["results"] == []


def check_source():
    first, second = SAMPLE
    result = fixture(rows=[dict(first, payment=None), second])
    assert result["meta"]["unknown_payments"] == 1 and result["meta"]["partial"]
    assert result["results"][0]["payment"] is None
    for bad in (None, {}, dict(first, name=""), dict(first, geo_shape=None), dict(first, payment=2),
                dict(first, geo_point_2d=second["geo_point_2d"]), dict(first, id=None)):
        result = fixture(rows=[bad, second])
        assert result["meta"]["partial"] and result["meta"]["skipped_positions"] == [1]
        assert result["results"][0]["id"] == second["id"]
    for bad in ([], [first], [{}, {}], {"results": SAMPLE}):
        assert fixture(rows=bad)["error"]["code"] == 6
    with patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime.fromisoformat("2029-01-01T12:00:00+00:00")
        data = fixture()
        assert data["meta"]["partial"] and data["meta"]["over_62_days_old"]
        clock.now.return_value = datetime.fromisoformat("2026-01-01T12:00:00+00:00")
        assert fixture()["error"]["code"] == 6


def check_network():
    for error, code in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="30"), 4),
                        (cli.nzfetch.Blocked("challenge"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
        with patch.object(cli.nzfetch, "fetch_json", side_effect=[INFO, error]):
            data = cli.read(["--json"])
        assert data["error"]["code"] == code and not data["results"]
        if isinstance(error, cli.nzfetch.RateLimited):
            assert data["error"]["retry_after"] == "30"


if __name__ == "__main__":
    check_fixture()
    check_bounds()
    check_source()
    check_network()
    print("[PASS] filters, locations, GeoJSON, missing fields, stale data and failures")
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
