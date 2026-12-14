#!/usr/bin/env python3
"""Deterministic repository contract test for nz-trains."""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import audit_skill  # noqa: E402


def _load_cli():
    spec = importlib.util.spec_from_file_location("nz_trains_cli_contract", SKILL_DIR / "scripts" / "cli.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _run_parser_contracts() -> tuple[int, list[str]]:
    cli = _load_cli()
    assertions = 0
    errors: list[str] = []

    def check(cond: bool, msg: str) -> None:
        nonlocal assertions
        assertions += 1
        if not cond:
            errors.append(msg)

    # 1. parse_duration_seconds: reject empty "PT"/"P", keep valid ISO durations including PT0S and negative
    check(cli.parse_duration_seconds("PT5M") == 300, "PT5M should be 300")
    check(cli.parse_duration_seconds("-PT1M30S") == -90, "-PT1M30S should be -90")
    check(cli.parse_duration_seconds("PT0S") == 0, "PT0S should be 0")
    check(cli.parse_duration_seconds("PT") is None, f"parse_duration_seconds('PT') returned {cli.parse_duration_seconds('PT')!r}, expected None")
    check(cli.parse_duration_seconds("P") is None, f"parse_duration_seconds('P') returned {cli.parse_duration_seconds('P')!r}, expected None")

    # 2. GTFS-RT StopTimeUpdate vs TripDescriptor schedule_relationship enums, string "CANCELED",
    #    trip-level deduplication in delayed_trips/cancelled_trips, and single-fetch caching in cmd_line
    routes = [
        {"route_id": "2", "route_short_name": "KPL", "route_type": 2, "route_long_name": "Kapiti Line"},
        {"route_id": "5", "route_short_name": "WRL", "route_type": 2, "route_long_name": "Wairarapa Line"},
    ]
    stops = [
        {"stop_id": "WELL", "stop_name": "Wellington Station", "location_type": 1},
        {"stop_id": "PORI", "stop_name": "Porirua Station", "location_type": 1},
        {"stop_id": "PAEK", "stop_name": "Paekakariki Station", "location_type": 1},
        {"stop_id": "MAST", "stop_name": "Masterton Station", "location_type": 1},
    ]
    trip_updates = {
        "header": {"timestamp": 1700000000},
        "entity": [
            # One delayed trip with 2 stop_time_updates -> must count as 1 delayed trip, not 2;
            # stop 2 has StopTimeUpdate.schedule_relationship=3 (UNSCHEDULED) which must NOT be CANCELED,
            # and stop 1 has StopTimeUpdate.schedule_relationship=1 (SKIPPED) which must NOT be ADDED.
            {
                "id": "e1",
                "trip_update": {
                    "trip": {"trip_id": "T1", "route_id": "2", "schedule_relationship": 0},
                    "stop_time_update": [
                        {"stop_id": "WELL", "stop_sequence": 1, "schedule_relationship": 1, "departure": {"delay": 180}},
                        {"stop_id": "PORI", "stop_sequence": 2, "schedule_relationship": 3, "arrival": {"delay": 240}},
                    ],
                },
            },
            # Trip cancelled using string enum "CANCELED" with 2 stop_time_updates -> cancelled=True, 1 cancelled trip
            {
                "id": "e2",
                "trip_update": {
                    "trip": {"trip_id": "T2", "route_id": "5", "schedule_relationship": "CANCELED"},
                    "stop_time_update": [
                        {"stop_id": "WELL", "stop_sequence": 1},
                        {"stop_id": "MAST", "stop_sequence": 2},
                    ],
                },
            },
            # Stop-only relationship without trip-level schedule_relationship: 1 => SKIPPED, 3 => UNSCHEDULED
            {
                "id": "e3",
                "trip_update": {
                    "trip": {"trip_id": "T3", "route_id": "2"},
                    "stop_time_update": [
                        {"stop_id": "PAEK", "stop_sequence": 3, "schedule_relationship": 3, "arrival": {"delay": 0}},
                    ],
                },
            },
        ],
    }
    vehicles = {"entity": []}
    alerts = {"entity": []}

    fetch_counts: dict[str, int] = {}

    def fake_request_json(path: str, params=None, timeout: int = 25):
        fetch_counts[path] = fetch_counts.get(path, 0) + 1
        if path == "/gtfs/routes":
            return routes
        if path == "/gtfs/stops":
            return stops
        if path == "/gtfs-rt/tripupdates":
            return trip_updates
        if path == "/gtfs-rt/vehiclepositions":
            return vehicles
        if path == "/gtfs-rt/servicealerts":
            return alerts
        raise AssertionError(f"unexpected path: {path}")

    cli._CACHE.clear()
    orig_req = cli.request_json
    cli.request_json = fake_request_json
    try:
        rows = cli.trip_update_rows()
        t1_rows = [r for r in rows if r["trip_id"] == "T1"]
        t2_rows = [r for r in rows if r["trip_id"] == "T2"]
        t3_rows = [r for r in rows if r["trip_id"] == "T3"]

        check(len(t1_rows) == 2 and not any(r["cancelled"] for r in t1_rows),
              f"StopTimeUpdate.schedule_relationship=3 (UNSCHEDULED) misclassified as cancelled: {t1_rows}")
        check(len(t3_rows) == 1 and t3_rows[0]["schedule_relationship"] == "UNSCHEDULED" and not t3_rows[0]["cancelled"],
              f"StopTimeUpdate.schedule_relationship=3 should be UNSCHEDULED (not CANCELED): {t3_rows}")
        check(len(t2_rows) == 2 and all(r["cancelled"] and r["schedule_relationship"] == "CANCELED" for r in t2_rows),
              f"string 'CANCELED' trip was dropped/misclassified: {t2_rows}")

        # Reset fetch counts and test cmd_line: each GTFS-RT endpoint must be fetched at most once,
        # and delayed_trips / cancelled_trips must count distinct trips, not stop updates.
        cli._CACHE.clear()
        fetch_counts.clear()
        out = io.StringIO()
        args = cli.build_parser().parse_args(["line", "KPL", "--json"])
        with contextlib.redirect_stdout(out):
            cli.cmd_line(args)
        kpl_payload = json.loads(out.getvalue())
        check(kpl_payload["status"]["delayed_trips"] == 1,
              f"delayed_trips counted stop updates instead of distinct trips: {kpl_payload['status']['delayed_trips']}")
        check(kpl_payload["status"]["cancelled_trips"] == 0,
              f"KPL cancelled_trips should be 0, got {kpl_payload['status']['cancelled_trips']}")
        for ep in ("/gtfs-rt/tripupdates", "/gtfs-rt/vehiclepositions", "/gtfs-rt/servicealerts"):
            check(fetch_counts.get(ep, 0) == 1, f"cmd_line fetched {ep} {fetch_counts.get(ep, 0)} times (expected 1)")

        # Also check WRL cancelled_trips == 1 (2 stop updates for 1 cancelled trip)
        wrl_status = next(r for r in cli.line_status_rows() if r["line"] == "WRL")
        check(wrl_status["cancelled_trips"] == 1 and wrl_status["delayed_trips"] == 1,
              f"WRL distinct trip counts wrong: {wrl_status}")
    finally:
        cli.request_json = orig_req
        cli._CACHE.clear()

    return assertions, errors


def main() -> int:
    result = audit_skill(SKILL_DIR)
    extra_assertions, extra_errors = _run_parser_contracts()
    result["fixture_assertions"] = int(result.get("fixture_assertions", 0)) + extra_assertions
    result["checks"].append("parser_contract")
    result["errors"].extend(extra_errors)
    result["ok"] = not result["errors"]
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
