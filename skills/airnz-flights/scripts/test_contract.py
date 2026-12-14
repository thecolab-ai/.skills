#!/usr/bin/env python3
"""Deterministic repository contract test and parser fixture checks for airnz-flights."""
from __future__ import annotations

import html
import importlib.util
import json
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
FIXTURES = SKILL / "tests" / "fixtures"
REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402

spec = importlib.util.spec_from_file_location("airnz_contract_cli", Path(__file__).with_name("cli.py"))
assert spec and spec.loader
cli = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = cli
spec.loader.exec_module(cli)


def assert_runtime_error(fn, label: str) -> None:
    try:
        fn()
    except RuntimeError:
        return
    except Exception as exc:  # noqa: BLE001
        raise AssertionError(f"{label}: expected RuntimeError, got {type(exc).__name__}: {exc}") from exc
    raise AssertionError(f"{label}: expected RuntimeError, but call succeeded")


def fixture_checks() -> None:
    # 1. Valid fare-page HTML fixture (direct + connecting, HTML-escaped variant)
    fare_html = (FIXTURES / "fare-page.html").read_text(encoding="utf-8")
    leg_rows = cli.extract_json_array(fare_html, '"legOptions"')
    assert len(leg_rows) == 2

    escaped_html = f"<div>{html.escape(fare_html)}</div>"
    assert len(cli.extract_json_array(escaped_html, '"legOptions"')) == 2

    result = cli.build_fare_result(
        leg_rows, "AKL", "WLG", "2026-12-01", 3, False, cli.booking_url("AKL", "WLG", "2026-12-01", 3), "fixture"
    )
    assert result["adults"] == 3
    assert "adults=3" in result["booking_search_url"]
    assert len(result["flights"]) == 2
    assert result["flights"][0]["lowest_fare"]["price"] == 119.5
    assert result["flights"][0]["lowest_fare"]["name"] == "Seat"
    assert result["flights"][1]["stops"] == 1

    direct_only = cli.build_fare_result(
        leg_rows, "AKL", "WLG", "2026-12-01", 2, True, cli.booking_url("AKL", "WLG", "2026-12-01", 2), "fixture"
    )
    assert len(direct_only["flights"]) == 1
    assert direct_only["flights"][0]["flights"][0]["flight_number"] == "NZ405"

    # 2. Valid timetable JSON fixture with adults propagation and leg sorting
    timetable_raw = json.loads((FIXTURES / "timetable.json").read_text(encoding="utf-8"))
    tt = cli.normalise_timetable(timetable_raw, "AKL", "WLG", "2026-12-01", False, adults=3)
    assert tt["adults"] == 3
    assert "adults=3" in tt["booking_search_url"]
    assert len(tt["flights"]) == 2
    assert "adults=3" in tt["flights"][0]["booking_url"]
    assert [leg["flight_number"] for leg in tt["flights"][1]["flights"]] == ["NZ501", "NZ502"]

    # Valid empty timetable (0 flights) remains allowed
    empty_tt = cli.normalise_timetable({"flights": []}, "AKL", "WLG", "2026-12-01", False, adults=2)
    assert empty_tt["flights"] == [] and empty_tt["adults"] == 2

    # 3. Redirect URL resolution: relative + absolute same-host allowed, off-host rejected
    assert cli.resolve_redirect_url("/vbook/actions/selectitinerary?id=1") == (
        "https://flightbookings.airnewzealand.co.nz/vbook/actions/selectitinerary?id=1"
    )
    assert cli.resolve_redirect_url("https://flightbookings.airnewzealand.co.nz/vbook/actions/selectitinerary?id=2") == (
        "https://flightbookings.airnewzealand.co.nz/vbook/actions/selectitinerary?id=2"
    )
    assert_runtime_error(
        lambda: cli.resolve_redirect_url("https://evil.invalid/vbook/actions/selectitinerary"),
        "off-host redirect rejected",
    )

    # 4. Malformed / schema-drifted parser inputs must raise RuntimeError (never uncaught TypeError/ValueError/AttributeError/JSONDecodeError or silent empty success)
    assert_runtime_error(
        lambda: cli.extract_json_array('"legOptions": [not valid json]', '"legOptions"'),
        "malformed legOptions JSON",
    )
    assert_runtime_error(
        lambda: cli.normalise_fare({"adultPrice": "$1.2.3"}),
        "malformed adultPrice",
    )
    assert_runtime_error(
        lambda: cli.normalise_fare({"s-price": float("nan")}),
        "NaN s-price rejected",
    )
    assert_runtime_error(
        lambda: cli.normalise_fare({"s-price": float("inf")}),
        "Inf s-price rejected",
    )
    assert_runtime_error(
        lambda: cli.normalise_leg_option({"noOfFlights": "bad"}),
        "invalid noOfFlights",
    )
    assert_runtime_error(
        lambda: cli.normalise_leg_option({"departureDateTime": ["bad", 1, 2, 3, 4]}),
        "invalid departureDateTime parts",
    )
    # Null nested airport dict must not crash with AttributeError
    partial = cli.normalise_leg_option({"flights": [{"originAirport": {"airport": None}}]})
    assert partial["flights"][0]["origin"] is None

    # Mixed int/str keys in timetable legs must not crash with TypeError
    mixed = cli.normalise_timetable(
        {"flights": [{"Flight": "NZ1", "legs": {"0": {"flight": "NZ1"}, "extra": {"flight": "NZ2"}}}]},
        "AKL",
        "WLG",
        "2026-12-01",
        False,
    )
    assert [leg["flight_number"] for leg in mixed["flights"][0]["flights"]] == ["NZ1", "NZ2"]

    assert_runtime_error(
        lambda: cli.normalise_timetable([], "AKL", "WLG", "2026-12-01", False),  # type: ignore[arg-type]
        "non-dict timetable JSON",
    )
    assert_runtime_error(
        lambda: cli.normalise_timetable({"unexpected": True}, "AKL", "WLG", "2026-12-01", False),
        "schema-drifted timetable missing flights",
    )
    assert_runtime_error(
        lambda: cli.build_fare_result(["not-a-dict"], "AKL", "WLG", "2026-12-01", 1, False, "https://flightbookings.airnewzealand.co.nz/", "fixture"),
        "non-dict row in legOptions",
    )


if __name__ == "__main__":
    fixture_checks()
    raise SystemExit(run_contract_test(SKILL))
