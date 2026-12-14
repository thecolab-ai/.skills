#!/usr/bin/env python3
"""Deterministic repository contract test and GTFS/GTFS-RT fixture checks for at-transport."""
from __future__ import annotations

import argparse
import contextlib
import importlib.util
import io
import json
import os
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
FIXTURES = SKILL / "tests" / "fixtures"
REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402

spec = importlib.util.spec_from_file_location("at_transport_contract_cli", Path(__file__).with_name("cli.py"))
assert spec and spec.loader
cli = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = cli
spec.loader.exec_module(cli)


def fixture_checks() -> None:
    stops_payload = json.loads((FIXTURES / "gtfs-stops.json").read_text(encoding="utf-8"))
    routes_payload = json.loads((FIXTURES / "gtfs-routes.json").read_text(encoding="utf-8"))
    alerts_payload = json.loads((FIXTURES / "gtfs-rt-alerts.json").read_text(encoding="utf-8"))
    trips_payload = json.loads((FIXTURES / "gtfs-rt-tripupdates.json").read_text(encoding="utf-8"))

    def fake_request_json(path: str, timeout: int = 15):
        if path == "/gtfs/v3/stops":
            return stops_payload
        if path == "/gtfs/v3/routes":
            return routes_payload
        if path == "/realtime/legacy/servicealerts":
            return alerts_payload
        if path == "/realtime/legacy/tripupdates":
            return trips_payload
        if path == "/realtime/legacy/vehiclelocations":
            return {"response": {"entity": []}}
        raise AssertionError(f"unexpected path: {path}")

    original_req = cli.request_json
    cli._stops_cache = None
    cli._routes_cache = None
    cli.request_json = fake_request_json
    try:
        # 1. search_stops and nearby_stops handle null stop fields safely
        found = cli.search_stops("britomart")
        assert len(found) == 2
        near = cli.nearby_stops(-36.8442, 174.7681, radius_m=500)
        assert all(s["stop_id"] != "null-coords" for s in near) and len(near) == 2

        # 2. get_service_alerts handles empty/null translation arrays without crashing,
        #    and cmd_alerts retains always-active alerts with empty active_period.
        alerts = cli.get_service_alerts()
        assert len(alerts) == 2
        assert alerts[0]["header_text"] == "" and alerts[0]["description_text"] == ""
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            cli.cmd_alerts(argparse.Namespace(limit=None, json=True))
        alert_out = json.loads(buf.getvalue())
        assert alert_out["total_active"] == 2, f"always-active alert was dropped: {alert_out}"

        # 3. get_departures handles mixed realtime+scheduled (no TypeError in sort),
        #    list-shaped stop_time_update, and explicit delay=0 (must not fall through to 300/600).
        deps = cli.get_departures("133")["departures"]
        assert len(deps) == 2, f"expected 2 departures (dict + list stop_time_update), got {deps}"
        by_trip = {d["trip_id"]: d for d in deps}
        assert by_trip["t1"]["delay_seconds"] == 0, f"explicit delay=0 was overwritten: {by_trip['t1']}"
        assert by_trip["t2"]["delay_seconds"] == 120

        # 4. get_network_status handles null delay without TypeError
        status = cli.get_network_status()
        assert status["active_trips"] == 2 and status["alerts_count"] == 2
    finally:
        cli.request_json = original_req
        cli._stops_cache = None
        cli._routes_cache = None

    # 4b. get_network_status counts each trip once even with multiple stop_time_updates
    #     and does not weight avg_delay_seconds or on_time_percentage by stop count.
    multi_stop_single_trip = {
        "response": {
            "entity": [
                {
                    "id": "tu-two-stops",
                    "trip_update": {
                        "trip": {"trip_id": "t-single", "route_id": "STH-201", "start_time": "09:00:00"},
                        "stop_time_update": [
                            {"stop_id": "133-p1", "departure": {"delay": 300}},
                            {"stop_id": "133-p2", "departure": {"delay": 300}},
                        ],
                        "delay": 300,
                    },
                }
            ]
        }
    }
    weighted_stops_two_trips = {
        "response": {
            "entity": [
                {
                    "id": "tu-delayed-1stop",
                    "trip_update": {
                        "trip": {"trip_id": "t-delayed", "route_id": "STH-201", "start_time": "09:00:00"},
                        "stop_time_update": [
                            {"stop_id": "133-p1", "departure": {"delay": 300}},
                        ],
                        "delay": 300,
                    },
                },
                {
                    "id": "tu-ontime-3stops",
                    "trip_update": {
                        "trip": {"trip_id": "t-ontime", "route_id": "STH-201", "start_time": "09:05:00"},
                        "stop_time_update": [
                            {"stop_id": "133-p1", "departure": {"delay": 0}},
                            {"stop_id": "133-p2", "departure": {"delay": 0}},
                            {"stop_id": "133-p3", "departure": {"delay": 0}},
                        ],
                        "delay": 0,
                    },
                },
            ]
        }
    }
    list_start_date_trip = {
        "response": {
            "entity": [
                {
                    "id": "tu-list-start-date",
                    "trip_update": {
                        "trip": {
                            "trip_id": "t-list-date",
                            "route_id": "STH-201",
                            "start_date": ["20261215"],
                            "start_time": "09:10:00",
                        },
                        "stop_time_update": [
                            {"stop_id": "133-p1", "departure": {"delay": 180}},
                            {"stop_id": "133-p2", "departure": {"delay": 180}},
                        ],
                        "delay": 180,
                    },
                }
            ]
        }
    }
    for payload, expected in (
        (multi_stop_single_trip, {"active_trips": 1, "delayed_trips": 1, "avg_delay_seconds": 300, "on_time_percentage": 0.0}),
        (weighted_stops_two_trips, {"active_trips": 2, "delayed_trips": 1, "avg_delay_seconds": 150, "on_time_percentage": 50.0}),
        (list_start_date_trip, {"active_trips": 1, "delayed_trips": 1, "avg_delay_seconds": 180, "on_time_percentage": 0.0}),
    ):
        def _fake_status_req(path: str, timeout: int = 15, _p=payload):
            if path == "/realtime/legacy/servicealerts":
                return {"response": {"entity": []}}
            if path == "/realtime/legacy/tripupdates":
                return _p
            if path == "/realtime/legacy/vehiclelocations":
                return {"response": {"entity": []}}
            raise AssertionError(f"unexpected path: {path}")

        cli.request_json = _fake_status_req
        try:
            st = cli.get_network_status()
            for field, want in expected.items():
                assert st[field] == want, f"expected {field}={want}, got {st[field]} in {st}"
        finally:
            cli.request_json = original_req

    # 5. format_nz_full uses NZDT in summer and NZST in winter (not hardcoded NZST)
    summer = cli.format_nz_full("2026-12-15T00:00:00Z")
    winter = cli.format_nz_full("2026-07-15T00:00:00Z")
    assert "NZDT" in summer, f"expected NZDT in summer, got {summer!r}"
    assert "NZST" in winter, f"expected NZST in winter, got {winter!r}"

    # 6. parse_lat_lon rejects non-finite and out-of-range coordinates
    for bad in ("nan,174.7", "inf,174.7", "-91,174.7", "-36.8,181"):
        try:
            cli.parse_lat_lon(bad)
            raise AssertionError(f"parse_lat_lon should reject {bad!r}")
        except argparse.ArgumentTypeError:
            pass

    # 7. cmd_route must not swallow missing AT_API_KEY (exit 3) into a second network call
    old_key = os.environ.pop("AT_API_KEY", None)
    calls: list[str] = []
    orig_get_routes = cli.get_routes_map
    cli.get_routes_map = lambda: (calls.append("routes_map") or {})
    try:
        try:
            cli.cmd_route(argparse.Namespace(route_id="STH-201", json=True))
            raise AssertionError("expected SystemExit(3) without AT_API_KEY")
        except SystemExit as exc:
            assert exc.code == 3, f"expected exit 3, got {exc.code}"
        assert calls == [], f"cmd_route made redundant fallback call on missing API key: {calls}"
    finally:
        cli.get_routes_map = orig_get_routes
        if old_key is not None:
            os.environ["AT_API_KEY"] = old_key


if __name__ == "__main__":
    fixture_checks()
    raise SystemExit(run_contract_test(SKILL))
