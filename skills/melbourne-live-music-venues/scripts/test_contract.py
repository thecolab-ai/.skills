#!/usr/bin/env python3
"""Offline venue directory, map and network checks."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import INFO, SAMPLE, check_fixture, fixture
from contract_test import run_contract_test


def check_bounds():
    first = SAMPLE[0]
    box = f"{first['lon']},{first['lat']},145,-37"
    result = fixture("--bbox", box, "--search", "SWANSTON", "--type", "Performance space")
    assert [r["venue_name"] for r in result["results"]] == ["Melbourne Town Hall"]
    for args in (["--bbox", "NaN,-38,145,-37"], ["--bbox", "145,-38,144,-37"],
                 ["--bbox", "0,0,1,1"], ["--type", "Unknown"], ["--search", " "],
                 ["--type", "Performance space", "--search", "Whitehart"]):
        data = fixture(*args, "--format", "geojson")
        assert data["error"]["code"] == 2 and data["results"] == []


def check_source():
    first, second = SAMPLE
    sample = dict(first, venue_name="Café Segovia", venue_address="Queen’s Road")
    for query in ("Cafe Segovia", "Queen's Road"):
        assert fixture("--search", query, rows=[sample, second])["results"][0]["venue_name"] == "Café Segovia"
    for bad in (None, {}, dict(first, lon=0), dict(first, geolocation=None), dict(first, lat=float("nan")),
                dict(first, website="javascript:test"), dict(first, venue_name="")):
        result = fixture(rows=[bad, second])
        assert result["meta"]["partial"] and result["meta"]["skipped_positions"] == [1]
        assert result["results"][0]["venue_name"] == second["venue_name"]
        assert fixture("--search", "zzqxv", rows=[bad, second])["error"]["code"] == 6
    with patch.object(cli.nzfetch, "fetch_json", return_value=dict(INFO, error="unavailable")):
        assert cli.read([])["error"]["code"] == 6
    from copy import deepcopy
    info = deepcopy(INFO)
    info["metas"]["default"]["records_count"] = 0
    empty = fixture(rows=SAMPLE[:0], info=info)
    assert "error" not in empty and empty["results"] == []
    assert empty["meta"]["latest_data"] and "No venues listed" in empty["meta"]["note"]
    for bad in ([], [first], [{}, {}], {"results": SAMPLE}):
        assert fixture(rows=bad)["error"]["code"] == 6
    with patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime.fromisoformat("2029-01-01T12:00:00+00:00")
        data = fixture()
        assert data["meta"]["partial"] and data["meta"]["over_two_years_old"]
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
    assert cli.plain("Hawke’s  Bay – Türkiye") == cli.plain("Hawkes Bay-Turkiye") == "hawkes bay turkiye"
    check_fixture()
    check_bounds()
    check_source()
    check_network()
    print("[PASS] filters, locations, GeoJSON, missing fields, stale data and failures")
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
