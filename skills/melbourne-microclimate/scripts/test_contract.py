#!/usr/bin/env python3
"""Exercise incomplete pages, dates, range flags and device matching."""
import io
import json
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import NOW, SAMPLE, check_fixture, fixture
from contract_test import run_contract_test


def check_page():
    geo = fixture("--bbox", "144.967,-37.819,144.969,-37.818", "--format", "geojson")
    feature, = geo["features"]
    assert feature["geometry"]["coordinates"] == [144.9678474, -37.8184515]
    row, = fixture("--device", "ictmicroclimate-04")["results"]
    assert row["stale"] and row["averagewindspeed"] == 0 and not row["missing"]
    assert fixture(now=NOW + timedelta(hours=1))["meta"]["stale_devices"] == 3
    assert fixture(now=NOW - timedelta(days=1))["error"]["code"] == 6
    for args in [("--device", "04"), ("--location", " "), ("--location", "Narnia"), ("--bbox", "4,nan,5,6")]:
        assert fixture(*args)["error"]["code"] == 2
    sample = deepcopy(SAMPLE)
    sample["sensors"].update(total_count=0, results=[])
    with patch.object(cli.nzfetch, "fetch_json", return_value=sample["sensors"]) as fetch:
        empty = cli.read([], NOW)
    fetch.assert_called_once()
    assert "error" not in empty and empty["results"] == []
    assert "No sensor readings listed" in empty["meta"]["note"]
    for page in ("sensors", "latest"):
        for expected in [0, 2, 4, 100]:
            data = deepcopy(SAMPLE)
            data[page]["total_count"] = expected
            assert fixture(sample=data)["error"]["code"] == 6
        data = deepcopy(SAMPLE)
        data[page]["results"][1] = data[page]["results"][0]
        assert fixture(sample=data)["error"]["code"] == 6
    data = deepcopy(SAMPLE)
    data["latest"]["results"].pop()
    data["latest"]["total_count"] = 2
    assert fixture(sample=data)["error"]["code"] == 6


def check_fields():
    for key, value in (("relativehumidity", "high"), ("latlong", {"lon": -37, "lat": 144}),
                       ("received_at", "2026-12-23T11:33:50+00:00"), ("device_id", "bogus"),
                       ("noise", float("nan")), ("pm10", False)):
        data = deepcopy(SAMPLE)
        data["latest"]["results"][0][key] = value
        assert fixture(sample=data)["error"]["code"] == 6
    data = deepcopy(SAMPLE)
    data["latest"]["results"][0]["relativehumidity"] = 101
    assert fixture(sample=data)["results"][0]["outside_range"] == ["relativehumidity"]
    del data["latest"]["results"][0]["pm25"]
    assert fixture(sample=data)["error"]["code"] == 6
    data = deepcopy(SAMPLE)
    data["sensors"]["results"][0]["device_id"] = "invalid' ID"
    assert fixture(sample=data)["error"]["code"] == 6


def check_errors():
    with patch.object(cli.nzfetch, "fetch_json", return_value=dict(total_count=0, results=[], error="unavailable")):
        assert cli.read([])["error"]["code"] == 6
    for error, code in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="30"), 4),
                        (cli.nzfetch.Blocked("challenge"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
        out = io.StringIO()
        with patch.object(cli.nzfetch, "fetch_json", side_effect=[SAMPLE["sensors"], error]), redirect_stdout(out):
            assert cli.main(["--json"]) == code
        data = json.loads(out.getvalue())
        assert not data["results"] and data["error"]["code"] == code
        if isinstance(error, cli.nzfetch.RateLimited):
            assert data["error"]["retry_after"] == "30"


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bay – Türkiye") == cli.plain("Hawkes Bay-Turkiye") == "hawkes bay turkiye"
    check_fixture()
    check_page()
    check_fields()
    check_errors()
    print("[PASS] latest device timestamps, units, gaps, range flags and network errors")
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
