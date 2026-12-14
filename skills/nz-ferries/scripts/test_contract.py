#!/usr/bin/env python3
"""Deterministic repository contract and fixture tests for nz-ferries."""
from __future__ import annotations

import contextlib
import datetime
import importlib.util
import io
import json
import os
import sys
import zipfile
from pathlib import Path
from unittest.mock import patch

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
FIXTURES_DIR = SKILL_DIR / "tests" / "fixtures"
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import audit_skill  # noqa: E402
import nzfetch  # noqa: E402


def _load_cli():
    cli_path = SKILL_DIR / "scripts" / "cli.py"
    spec = importlib.util.spec_from_file_location("nz_ferries_contract_cli", cli_path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _zip_from_dir(directory: Path) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for path in sorted(directory.glob("*.txt")):
            zf.writestr(path.name, path.read_text(encoding="utf-8"))
    return buf.getvalue()


def _zip_from_tables(tables: dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, content in tables.items():
            zf.writestr(name, content)
    return buf.getvalue()


def _synthetic_sealink_response(route_id: str, day: datetime.date) -> dict:
    return {
        "operator": "sealink",
        "route": route_id,
        "route_name": "Auckland to Waiheke Island" if route_id == "auckland-waiheke" else "Waiheke Island to Auckland",
        "date": day.isoformat(),
        "source_url": "https://www.sealink.co.nz/ferry-schedules",
        "source_fetched_at": "2026-05-24T00:00:00Z",
        "count": 1,
        "sailings": [
            {
                "operator": "sealink",
                "operator_name": "SeaLink",
                "route": route_id,
                "route_name": "Auckland to Waiheke Island",
                "date": day.isoformat(),
                "departure_location": "Auckland East, Half Moon Bay",
                "arrival_location": "Waiheke Island, Kennedy Point",
                "departure_time": "8:00 AM",
                "arrival_time": "8:45 AM",
                "departure_datetime": f"{day.isoformat()}T08:00:00+12:00",
                "arrival_datetime": f"{day.isoformat()}T08:45:00+12:00",
                "vessel": "Synthetic SeaLink",
                "status": "available",
                "source": "sealink.co.nz",
                "source_url": "https://www.sealink.co.nz/ferry-schedules",
            }
        ],
    }


def _run_fixture_tests() -> tuple[list[str], list[str], int]:
    cli = _load_cli()
    errors: list[str] = []
    checks: list[str] = []
    assertions = 0

    def run_case(name: str, fn) -> None:
        nonlocal assertions
        try:
            count = fn()
            assertions += count
            checks.append(name)
        except (Exception, SystemExit) as exc:
            errors.append(f"{name}: {type(exc).__name__}: {exc}")

    sealink_alerts_html = (FIXTURES_DIR / "sealink_alerts.html").read_text(encoding="utf-8")
    bluebridge_alerts_html = (FIXTURES_DIR / "bluebridge_alerts.html").read_text(encoding="utf-8")
    bluebridge_tt_html = (FIXTURES_DIR / "bluebridge_timetable.html").read_text(encoding="utf-8")
    interislander_tt_html = (FIXTURES_DIR / "interislander_timetable.html").read_text(encoding="utf-8")
    at_alerts_payload = json.loads((FIXTURES_DIR / "at_service_alerts.json").read_text(encoding="utf-8"))
    gtfs_rotated_zip = _zip_from_dir(FIXTURES_DIR / "at_gtfs_rotated")
    interislander_disruptions = [
        {
            "id": 9001,
            "title": "Synthetic Cook Strait weather update",
            "summary": "<p>Allow extra check-in time.</p>",
            "last_edited": "2026-05-24T08:00:00+12:00",
            "start": "2026-05-24T00:00:00+12:00",
            "end": "2026-05-25T00:00:00+12:00",
            "no_banner": False,
        }
    ]

    # 1. alerts without --operator when AT_API_KEY is unset returns public alerts + warning
    def test_alerts_without_operator_unset_at_key() -> int:
        def fake_text(url: str, **kw) -> str:
            if url == cli.SEALINK_ALERTS:
                return sealink_alerts_html
            if url == cli.BLUEBRIDGE_ALERTS:
                return bluebridge_alerts_html
            raise AssertionError(f"unexpected URL {url}")

        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("AT_API_KEY", None)
            with patch.object(cli, "request_text", side_effect=fake_text), \
                 patch.object(cli, "request_json", return_value=interislander_disruptions):
                data = cli.fetch_alerts(None)
        ops = {item["operator"] for item in data["alerts"]}
        assert ops == {"sealink", "interislander", "bluebridge"}, f"expected all 3 public alert operators, got {ops}"
        assert data["count"] == 5, f"expected 5 public alerts, got {data['count']}"
        assert data.get("operators_returned") == ["sealink", "interislander", "bluebridge"], data.get("operators_returned")
        assert any("AT_API_KEY" in w and "Fullers360" in w for w in data.get("warnings") or []), (
            f"expected explicit AT_API_KEY warning, got {data.get('warnings')}"
        )

        # Neighbouring valid input: when AT_API_KEY IS set, all 4 operators are returned with no AT_API_KEY warning
        with patch.dict(os.environ, {"AT_API_KEY": "synthetic-key"}, clear=False), \
             patch.object(cli, "request_text", side_effect=fake_text), \
             patch.object(cli, "request_json", return_value=interislander_disruptions), \
             patch.object(cli, "at_request_json", return_value=at_alerts_payload):
            all_four = cli.fetch_alerts(None)
            only_sl = cli.fetch_alerts("sealink")
        assert all_four.get("operators_returned") == ["sealink", "interislander", "bluebridge", "fullers360"]
        assert all_four["count"] == 7 and all_four["warnings"] == []
        assert only_sl.get("operators_returned") == ["sealink"] and only_sl["count"] == 2
        return 8

    run_case("alerts_without_operator_unset_at_key", test_alerts_without_operator_unset_at_key)

    # 2. alerts --operator fullers when AT_API_KEY is unset fails closed with exit 3
    def test_alerts_fullers_unset_at_key_fails_closed() -> int:
        err_buf = io.StringIO()
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("AT_API_KEY", None)
            with contextlib.redirect_stderr(err_buf):
                try:
                    cli.fetch_alerts("fullers360")
                except SystemExit as exc:
                    assert exc.code == 3, f"expected exit 3, got {exc.code}"
                else:
                    raise AssertionError("expected SystemExit(3) when AT_API_KEY is unset for --operator fullers")
        assert "AT_API_KEY" in err_buf.getvalue()
        return 2

    run_case("alerts_fullers_unset_at_key_fails_closed", test_alerts_fullers_unset_at_key_fails_closed)

    # 3. alerts when ALL queried public operators fail must exit non-zero (fail closed)
    def test_alerts_all_public_fail_closed() -> int:
        def always_blocked(url: str, **kw):
            cli.die(f"network error calling {url}: blocked", 4)

        err_buf = io.StringIO()
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("AT_API_KEY", None)
            with patch.object(cli, "request_text", side_effect=always_blocked), \
                 patch.object(cli, "request_json", side_effect=always_blocked), \
                 contextlib.redirect_stderr(err_buf):
                try:
                    cli.fetch_alerts(None)
                except SystemExit as exc:
                    assert exc.code == 4, f"expected exit 4 when all public alerts are blocked, got {exc.code}"
                else:
                    raise AssertionError("expected non-zero SystemExit when all public alert sources fail")
        return 1

    run_case("alerts_all_public_fail_closed", test_alerts_all_public_fail_closed)

    # 4. rotated AT GTFS-RT alert route_id + route_type=4 matching (and bus exclusion)
    def test_fullers_alerts_rotated_routes() -> int:
        with patch.object(cli, "at_request_json", return_value=at_alerts_payload):
            alerts = cli.fullers_alerts()
        ids = {item["id"] for item in alerts}
        assert ids == {"synthetic-dev-rotated", "synthetic-ferry-route-type"}, f"unexpected alert ids: {ids}"
        assert "synthetic-bus-ignored" not in ids
        return 2

    run_case("fullers_alerts_rotated_routes", test_fullers_alerts_rotated_routes)

    # 5. sailings auckland-waiheke and waiheke-auckland include BOTH SeaLink and Fullers360
    def test_sailings_waiheke_includes_fullers_and_sealink() -> int:
        day = datetime.date(2026, 5, 24)
        with patch.object(cli, "sealink_sailings", side_effect=lambda rid, r, d: _synthetic_sealink_response(rid, d)), \
             patch.object(cli, "at_gtfs_zip_bytes", return_value=gtfs_rotated_zip):
            combined = cli.fetch_sailings("auckland-waiheke", cli.ROUTES["auckland-waiheke"], day, None)
            reverse = cli.fetch_sailings("waiheke-auckland", cli.ROUTES["waiheke-auckland"], day, None)
            only_sl = cli.fetch_sailings("auckland-waiheke", cli.ROUTES["auckland-waiheke"], day, "sealink")
            only_f360 = cli.fetch_sailings("auckland-waiheke", cli.ROUTES["auckland-waiheke"], day, "fullers360")

        assert combined["operator"] == "combined", f"expected combined operator, got {combined['operator']}"
        assert combined.get("operators_returned") == ["sealink", "fullers360"], combined.get("operators_returned")
        assert [s["operator"] for s in combined["sailings"]] == ["sealink", "fullers360"]
        assert reverse.get("operators_returned") == ["sealink", "fullers360"]
        assert only_sl["operator"] == "sealink" and len(only_sl["sailings"]) == 1
        assert only_f360["operator"] == "fullers360" and len(only_f360["sailings"]) == 1

        # Neighbouring valid input: combined Cook Strait sailings (Interislander + Bluebridge)
        def fake_cook_text(url: str, **kw) -> str:
            if url == cli.INTERISLANDER_TIMETABLE:
                return interislander_tt_html
            if url == cli.BLUEBRIDGE_TIMETABLE:
                return bluebridge_tt_html
            raise AssertionError(f"unexpected URL {url}")

        with patch.object(cli, "request_text", side_effect=fake_cook_text):
            cook = cli.fetch_sailings("wellington-picton", cli.ROUTES["wellington-picton"], datetime.date(2026, 6, 10), None)
        assert cook["operator"] == "combined"
        assert cook.get("operators_returned") == ["interislander", "bluebridge"]
        assert {s["operator"] for s in cook["sailings"]} == {"interislander", "bluebridge"}

        # Partial failure: SeaLink unavailable -> Fullers still returned with explicit warning
        with patch.object(cli, "sealink_sailings", side_effect=lambda *a, **kw: cli.die("network error: SeaLink down", 5)), \
             patch.object(cli, "at_gtfs_zip_bytes", return_value=gtfs_rotated_zip):
            partial = cli.fetch_sailings("auckland-waiheke", cli.ROUTES["auckland-waiheke"], day, None)
        assert partial.get("operators_returned") == ["fullers360"]
        assert any("SeaLink" in w for w in partial.get("warnings") or [])

        # Total failure: both operators fail -> fail closed with exit 5
        err_buf = io.StringIO()
        with patch.object(cli, "sealink_sailings", side_effect=lambda *a, **kw: cli.die("network error: SeaLink down", 5)), \
             patch.object(cli, "fullers_sailings", side_effect=lambda *a, **kw: cli.die("network error: GTFS down", 5)), \
             contextlib.redirect_stderr(err_buf):
            try:
                cli.fetch_sailings("auckland-waiheke", cli.ROUTES["auckland-waiheke"], day, None)
            except SystemExit as exc:
                assert exc.code == 5, f"expected exit 5 when all sailing operators fail, got {exc.code}"
            else:
                raise AssertionError("expected non-zero SystemExit when all operators fail on auckland-waiheke")
        return 12

    run_case("sailings_waiheke_includes_fullers_and_sealink", test_sailings_waiheke_includes_fullers_and_sealink)

    # 6. Dynamic AT GTFS route_id/stop_id resolution & fail-closed schema drift
    def test_gtfs_dynamic_resolution_and_drift() -> int:
        day = datetime.date(2026, 5, 24)
        with patch.object(cli, "at_gtfs_zip_bytes", return_value=gtfs_rotated_zip):
            # Rotated route_id + stop_code hash (MTIA-215, 9711-f00ba411 -> 9790-c0ffee99)
            waiheke = cli.fullers_sailings("auckland-waiheke", cli.ROUTES["auckland-waiheke"], day)
            assert waiheke["count"] == 1, f"expected 1 rotated Waiheke sailing, got {waiheke['count']}"
            assert waiheke["gtfs_route_ids"] == ["MTIA-215"]
            assert waiheke["sailings"][0]["departure_time"] == "8:15 AM"

            # Rotated route_id + changed pier stop_codes resolved by terminal stop_name
            devonport = cli.fullers_sailings("auckland-devonport", cli.ROUTES["auckland-devonport"], day)
            assert devonport["count"] == 1, f"expected 1 rotated Devonport sailing, got {devonport['count']}"
            assert devonport["gtfs_route_ids"] == ["DEV-215"]
            assert devonport["sailings"][0]["departure_location"] == "Downtown Ferry Terminal Pier 9"
            assert devonport["sailings"][0]["arrival_location"] == "Devonport Ferry Terminal"

            # Neighbouring valid input: valid feed, date outside calendar -> empty sailings (exit 0)
            out_of_cal = cli.fullers_sailings("auckland-devonport", cli.ROUTES["auckland-devonport"], datetime.date(2027, 2, 1))
            assert out_of_cal["count"] == 0 and out_of_cal["sailings"] == []

        # Neighbouring valid input: unrotated exact GTFS IDs + calendar_dates.txt only (no calendar.txt)
        exact_cal_dates_zip = _zip_from_tables(
            {
                "agency.txt": "agency_id,agency_name\nFGL,Fullers360\n",
                "routes.txt": "route_id,agency_id,route_short_name,route_long_name,route_type\nMTIA-209,FGL,MTIA,Downtown to Waiheke,4\n",
                "stops.txt": "stop_id,stop_code,stop_name\n9711-113c104a,9711,Downtown Pier 11\n9790-3b0a55c0,9790,Matiatia\n",
                "calendar_dates.txt": "service_id,date,exception_type\nSVC-EXACT,20260524,1\n",
                "trips.txt": "route_id,service_id,trip_id,trip_headsign\nMTIA-209,SVC-EXACT,T-EXACT,Waiheke\n",
                "stop_times.txt": "trip_id,arrival_time,departure_time,stop_id,stop_sequence\nT-EXACT,07:00:00,07:00:00,9711-113c104a,1\nT-EXACT,07:40:00,07:40:00,9790-3b0a55c0,2\n",
            }
        )
        with patch.object(cli, "at_gtfs_zip_bytes", return_value=exact_cal_dates_zip):
            exact_res = cli.fullers_sailings("auckland-waiheke", cli.ROUTES["auckland-waiheke"], day)
        assert exact_res["count"] == 1 and exact_res["gtfs_route_ids"] == ["MTIA-209"]

        # Fail closed (exit 6) when GTFS routes.txt has no matching ferry route
        no_ferry_zip = _zip_from_tables(
            {
                "agency.txt": "agency_id,agency_name\nATB,AT Bus\n",
                "routes.txt": "route_id,agency_id,route_short_name,route_long_name,route_type\nBUS-70,ATB,70,City to Botany,3\n",
                "stops.txt": "stop_id,stop_code,stop_name\n1001-bus,1001,Bus Stop A\n",
                "calendar.txt": "service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date\nS1,1,1,1,1,1,1,1,20260101,20261231\n",
                "calendar_dates.txt": "service_id,date,exception_type\n",
                "trips.txt": "route_id,service_id,trip_id,trip_headsign\n",
                "stop_times.txt": "trip_id,arrival_time,departure_time,stop_id,stop_sequence\n",
            }
        )
        err_buf = io.StringIO()
        with patch.object(cli, "at_gtfs_zip_bytes", return_value=no_ferry_zip), contextlib.redirect_stderr(err_buf):
            try:
                cli.fullers_sailings("auckland-devonport", cli.ROUTES["auckland-devonport"], day)
            except SystemExit as exc:
                assert exc.code == 6, f"expected exit 6 on GTFS route drift, got {exc.code}"
            else:
                raise AssertionError("expected SystemExit(6) when GTFS routes.txt has no matching ferry route")

        # Fail closed (exit 6) when GTFS stops.txt has no matching terminal stops
        no_stops_zip = _zip_from_tables(
            {
                "agency.txt": "agency_id,agency_name\nFGL,Fullers360\n",
                "routes.txt": "route_id,agency_id,route_short_name,route_long_name,route_type\nDEV-215,FGL,DEV,Downtown to Devonport,4\n",
                "stops.txt": "stop_id,stop_code,stop_name\n1001-bus,1001,Unrelated Bus Stop\n",
                "calendar.txt": "service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date\nS1,1,1,1,1,1,1,1,20260101,20261231\n",
                "calendar_dates.txt": "service_id,date,exception_type\n",
                "trips.txt": "route_id,service_id,trip_id,trip_headsign\nDEV-215,S1,T1,Devonport\n",
                "stop_times.txt": "trip_id,arrival_time,departure_time,stop_id,stop_sequence\n",
            }
        )
        err_buf = io.StringIO()
        with patch.object(cli, "at_gtfs_zip_bytes", return_value=no_stops_zip), contextlib.redirect_stderr(err_buf):
            try:
                cli.fullers_sailings("auckland-devonport", cli.ROUTES["auckland-devonport"], day)
            except SystemExit as exc:
                assert exc.code == 6, f"expected exit 6 on GTFS stop drift, got {exc.code}"
            else:
                raise AssertionError("expected SystemExit(6) when GTFS stops.txt has no matching stops")
        return 11

    run_case("gtfs_dynamic_resolution_and_drift", test_gtfs_dynamic_resolution_and_drift)

    # 7. parse_period_ranges on hyphen, en-dash, em-dash, to, and Bluebridge HTML fixture
    def test_parse_period_ranges_and_bluebridge_fixture() -> int:
        expected = [(datetime.date(2026, 5, 1), datetime.date(2026, 9, 30))]
        for sample in (
            "Valid from 1 May 2026 - 30 September 2026",
            "Valid from 1 May 2026 \u2013 30 September 2026",
            "Valid from 1 May 2026 \u2014 30 September 2026",
            "Valid from 1 May 2026 \u2212 30 September 2026",
            "Valid from 1 May 2026 to 30 September 2026",
            "Valid from 1st May 2026 \u2013 30th Sept. 2026",
            "Valid from 1 May \u2013 30 September 2026",
        ):
            got = cli.parse_period_ranges(sample)
            assert got == expected, f"parse_period_ranges({sample!r}) -> {got}, expected {expected}"

        assert cli.parse_period_ranges("Valid from 31 February 2026 \u2013 10 March 2026") == []
        assert cli.parse_period_ranges("Valid from 1 November \u2013 31 March 2027") == [
            (datetime.date(2026, 11, 1), datetime.date(2027, 3, 31))
        ]
        assert cli.parse_period_ranges(
            "Valid from 1 May 2026 \u2013 30 September 2026 and 1 December 2026 \u2013 31 January 2027"
        ) == [
            (datetime.date(2026, 5, 1), datetime.date(2026, 9, 30)),
            (datetime.date(2026, 12, 1), datetime.date(2027, 1, 31)),
        ]
        assert cli.period_matches("Valid from 1 May 2026 \u2013 30 September 2026", datetime.date(2026, 6, 10)) is True
        assert cli.period_matches("Valid from 1 May 2026 \u2013 30 September 2026", datetime.date(2026, 12, 15)) is False
        assert cli.period_matches("General timetable", datetime.date(2026, 12, 15)) is True

        with patch.object(cli, "request_text", return_value=bluebridge_tt_html):
            winter_wed = cli.bluebridge_sailings("wellington-picton", datetime.date(2026, 6, 10))
            winter_sat = cli.bluebridge_sailings("wellington-picton", datetime.date(2026, 6, 13))
            summer_tue = cli.bluebridge_sailings("wellington-picton", datetime.date(2026, 12, 15))

        assert [s["departure_time"] for s in winter_wed["sailings"]] == ["8:15am", "1:30pm"], winter_wed["sailings"]
        assert [s["departure_time"] for s in winter_sat["sailings"]] == ["8:15am"], winter_sat["sailings"]
        assert winter_sat["skipped_by_day_restriction"] == 1
        assert [s["departure_time"] for s in summer_tue["sailings"]] == ["8:45am"], summer_tue["sailings"]
        return 17

    run_case("parse_period_ranges_and_bluebridge_fixture", test_parse_period_ranges_and_bluebridge_fixture)

    # 8. Interislander HTML fixture, non-finite JSON rejection, and allowlist enforcement
    def test_interislander_fixture_and_safety_guards() -> int:
        with patch.object(cli, "request_text", return_value=interislander_tt_html):
            north_south = cli.interislander_sailings("wellington-picton", datetime.date(2026, 5, 24))
            south_north = cli.interislander_sailings("picton-wellington", datetime.date(2026, 5, 24))
        assert [s["departure_time"] for s in north_south["sailings"]] == ["8:45am", "8:30pm"]
        assert north_south["sailings"][0]["vessel"] == "Kai\u0101rahi"
        assert north_south["sailings"][1]["arrival_datetime"].startswith("2026-05-25T00:00")
        assert [s["departure_time"] for s in south_north["sailings"]] == ["2:15pm"]

        # Non-finite money formatting, SeaLink slot validation, and allow_nan=False on JSON emission
        assert cli.money(49) == "$49.00"
        assert cli.money(float("nan")) == "-"
        assert cli.money(float("inf")) == "-"

        err_buf = io.StringIO()
        with contextlib.redirect_stderr(err_buf):
            try:
                cli.normalize_sealink_slot(
                    "auckland-waiheke",
                    cli.ROUTES["auckland-waiheke"],
                    datetime.date(2026, 5, 24),
                    {
                        "departureTime": "8:00 AM",
                        "arrivalTime": "8:45 AM",
                        "departureLocation": "Auckland",
                        "arrivalLocation": "Waiheke",
                        "ferryName": "Synthetic",
                        "fareTypes": [{"code": "ADULT", "price": float("nan")}],
                    },
                )
            except SystemExit as exc:
                assert exc.code == 6, f"expected exit 6 on non-finite SeaLink price, got {exc.code}"
            else:
                raise AssertionError("normalize_sealink_slot accepted NaN price")

        try:
            with contextlib.redirect_stdout(io.StringIO()):
                cli.emit({"bad": float("nan")}, True, lambda d: "")
        except ValueError:
            pass
        else:
            raise AssertionError("emit(..., as_json=True) accepted NaN instead of failing with allow_nan=False")

        # Strict JSON loading rejects NaN from upstream
        err_buf = io.StringIO()
        with patch.object(nzfetch, "fetch_bytes", return_value=(b'{"farePrice": NaN}', "application/json", cli.INTERISLANDER_DISRUPTIONS)), \
             contextlib.redirect_stderr(err_buf):
            try:
                cli.request_json(cli.INTERISLANDER_DISRUPTIONS)
            except SystemExit as exc:
                assert exc.code == 6, f"expected exit 6 on non-finite JSON, got {exc.code}"
            else:
                raise AssertionError("request_json accepted NaN instead of failing closed")

        # Outbound host allowlist rejects undeclared host
        err_buf = io.StringIO()
        with contextlib.redirect_stderr(err_buf):
            try:
                cli.request_text("https://evil.example/timetable")
            except SystemExit as exc:
                assert exc.code in {5, 7}, f"expected non-zero exit on disallowed host, got {exc.code}"
            else:
                raise AssertionError("request_text allowed undeclared outbound host")
        return 11

    run_case("interislander_fixture_and_safety_guards", test_interislander_fixture_and_safety_guards)

    return checks, errors, assertions


def main() -> int:
    result = audit_skill(SKILL_DIR)
    checks, errors, assertions = _run_fixture_tests()
    result["checks"] = list(result["checks"]) + checks
    result["errors"] = list(result["errors"]) + errors
    result["fixture_assertions"] = int(result["fixture_assertions"]) + assertions
    result["ok"] = not result["errors"]
    print(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
