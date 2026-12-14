#!/usr/bin/env python3
"""Deterministic repository contract and parser tests for nz-buses."""
from __future__ import annotations

import io
import json
import os
import subprocess
import sys
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = SKILL_DIR.parents[1]
sys.path.insert(0, str(REPO_ROOT / "lib"))
sys.path.insert(0, str(SKILL_DIR / "scripts"))

from contract_test import run_contract_test  # noqa: E402
import cli  # noqa: E402


SAMPLE_STOPS = [
    {
        "stop_id": "5011",
        "stop_code": "5011",
        "stop_name": "Lambton Quay North",
        "stop_desc": "Central",
        "stop_lat": -41.281,
        "stop_lon": 174.776,
        "location_type": 0,
    },
    {
        "stop_id": "5500",
        "stop_code": "5500",
        "stop_name": "Courtenay Place",
        "stop_desc": "Te Aro",
        "stop_lat": -41.293,
        "stop_lon": 174.782,
        "location_type": 0,
    },
]


def test_stops_query_flag_and_near_resolution() -> None:
    def fake_fetch_stops(route_id=None):
        return [cli.parse_stop(s) for s in SAMPLE_STOPS]

    def fake_stop_bus_routes(stop_id):
        return [{"route_id": "10", "route_short_name": "1", "route_type": "3"}]

    # Both --query flag (documented in SKILL.md) and positional query + --near must work.
    for argv in (
        ["stops", "--query", "Courtenay", "--near", "Lambton", "--json"],
        ["stops", "Courtenay", "--near", "Lambton", "--json"],
    ):
        buf = io.StringIO()
        with mock.patch.object(cli, "fetch_stops", side_effect=fake_fetch_stops), \
                mock.patch.object(cli, "stop_bus_routes", side_effect=fake_stop_bus_routes), \
                redirect_stdout(buf):
            rc = cli.main(argv)
        assert rc == 0, rc
        payload = json.loads(buf.getvalue())
        assert payload["query"] == "Courtenay", payload
        assert payload["near"]["input"] == "Lambton", payload
        assert payload["returned"] == 1, payload
        assert payload["stops"][0]["stop_id"] == "5500", payload
        assert payload["stops"][0]["distance_m"] > 0, payload


def test_as_list_fails_closed_on_schema_drift_and_allows_valid_empty() -> None:
    assert cli.as_list([]) == []
    assert cli.as_list({"departures": []}, "departures") == []
    assert cli.as_list({"header": {"gtfs_realtime_version": "2.0"}}, "entity") == []

    for bad, key in (
        ({"unexpected": 123}, "departures"),
        ({"departures": "not-a-list"}, "departures"),
        ("error", None),
        (None, "entity"),
        ([1, 2, 3], None),
    ):
        try:
            cli.as_list(bad, key)
            raise AssertionError(f"expected exit 6 for {bad!r}")
        except SystemExit as exc:
            assert exc.code == 6, (bad, exc.code)


def test_wheelchair_accessible_preserves_false() -> None:
    dep_false = cli.parse_departure({"service_id": "1", "wheelchair_accessible": False})
    assert dep_false["wheelchair_accessible"] is False, dep_false

    dep_camel_false = cli.parse_departure({"service_id": "1", "wheelchairAccessible": False})
    assert dep_camel_false["wheelchair_accessible"] is False, dep_camel_false

    dep_true = cli.parse_departure({"service_id": "1", "wheelchair_accessible": True})
    assert dep_true["wheelchair_accessible"] is True, dep_true

    dep_missing = cli.parse_departure({"service_id": "1"})
    assert dep_missing["wheelchair_accessible"] is None, dep_missing


def test_missing_api_key_exits_3_and_non_finite_json_exits_6() -> None:
    env = dict(os.environ)
    env.pop("METLINK_API_KEY", None)
    proc = subprocess.run(
        [sys.executable, str(SKILL_DIR / "scripts" / "cli.py"), "routes"],
        env=env,
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert proc.returncode == 3, (proc.returncode, proc.stderr)
    assert "METLINK_API_KEY" in proc.stderr, proc.stderr

    with mock.patch.dict(os.environ, {"METLINK_API_KEY": "test-key"}), \
            mock.patch.object(cli.nzfetch, "fetch_bytes", return_value=(b'[{"stop_lat": NaN}]', "application/json", "https://api.opendata.metlink.org.nz/v1/gtfs/stops")):
        try:
            cli.request_json("/gtfs/stops")
            raise AssertionError("expected exit 6 on NaN JSON")
        except SystemExit as exc:
            assert exc.code == 6, exc.code


def main() -> int:
    rc = run_contract_test(SKILL_DIR)
    if rc != 0:
        return rc
    test_stops_query_flag_and_near_resolution()
    test_as_list_fails_closed_on_schema_drift_and_allows_valid_empty()
    test_wheelchair_accessible_preserves_false()
    test_missing_api_key_exits_3_and_non_finite_json_exits_6()
    print("[PASS] nz-buses query, --near, schema drift, boolean, and exit-code contract tests")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
