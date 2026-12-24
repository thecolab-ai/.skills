#!/usr/bin/env python3
"""Check stages, shared sites, truncation, changed columns and errors."""
import io
import json
from contextlib import redirect_stdout
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check_fixture, fixture
from contract_test import run_contract_test


def check_sites():
    data = fixture("--area", "docklands", "--stage", "under construction", "--limit", "1")
    assert data["meta"]["total"] == 2 and data["meta"]["partial"]
    assert data["results"][0]["development_key"] == "X0016702"
    geo = fixture("--bbox", "144.9398,-37.8121,144.94,-37.812", "--format", "geojson")
    assert [f["properties"]["resi_dwellings"] for f in geo["features"]] == [299, 626]
    assert geo["features"][0]["geometry"]["coordinates"] == [144.9399098, -37.81204031]
    row, = fixture("--stage", "applied")["results"]
    assert row["car_spaces"] is None and row["bike_spaces"] is None
    for args in [(), ("--area", " "), ("--address", "Unknown"), ("--stage", "none"), ("--completed", "2027"),
                 ("--stage", "applied", "--completed", "2020"), ("--bbox", "1,2,nan,4")]:
        assert fixture(*args)["error"]["code"] == 2


def check_export():
    def invalid(rows):
        assert fixture("--address", "zen", rows=rows)["error"]["code"] == 6

    invalid([])
    empty = fixture("--address", "zen", rows=[], count=0)
    assert empty["results"] == [] and empty["meta"]["total"] == 0
    invalid(SAMPLE[:-1])
    invalid(SAMPLE[:-1] + SAMPLE[:1])
    for key, value in [("year_completed", "2020"), ("retail_flr", -1), ("geopoint", None), ("status", "UNKNOWN")]:
        rows = deepcopy(SAMPLE)
        rows[-1][key] = value
        invalid(rows)
    rows = deepcopy(SAMPLE)
    del rows[-1]["student_accommodation_units"]
    invalid(rows)
    assert fixture("--address", "zen", stamp="2025-01-01T10:00:00Z")["meta"]["stale"]
    assert fixture("--address", "zen", stamp="2027-01-01T00:00:00Z")["error"]["code"] == 6


def check_errors():
    with patch.object(cli.nzfetch, "fetch_json", return_value={"error": "unavailable"}):
        assert "source reported an error" in cli.read(["--address", "Zen"])["error"]["message"]
    for error, code in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="30"), 4),
                        (cli.nzfetch.Blocked("challenge"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
        out = io.StringIO()
        with patch.object(cli.nzfetch, "fetch_json", side_effect=error), redirect_stdout(out):
            assert cli.main(["--address", "Zen", "--json"]) == code
        data = json.loads(out.getvalue())
        assert not data["results"] and data["error"]["code"] == code
        if isinstance(error, cli.nzfetch.RateLimited):
            assert data["error"]["retry_after"] == "30"


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bay – Türkiye") == cli.plain("Hawkes Bay-Turkiye") == "hawkes bay turkiye"
    check_fixture()
    check_sites()
    check_export()
    check_errors()
    print("[PASS] development stages, shared sites, export checks and network errors")
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
