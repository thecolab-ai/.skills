#!/usr/bin/env python3
"""Deterministic repository contract test and parser checks for fuelclock-nz."""
from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import importlib.util
import io
import json
import math
import re
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

SKILL = Path(__file__).resolve().parents[1]
FIXTURES = SKILL / "tests" / "fixtures"
REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402

spec = importlib.util.spec_from_file_location("fuelclock_contract_cli", Path(__file__).with_name("cli.py"))
assert spec and spec.loader
cli = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = cli
spec.loader.exec_module(cli)

# Python 3.10 datetime.fromisoformat rejects trailing Z/z, hour-only offsets
# like +00/-05, colon-less +0000, and fractional seconds other than 3 or 6 digits.
_PY310_ISO_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}"
    r"(?:.\d{2}:\d{2}(?::\d{2}(?:\.(?:\d{3}|\d{6}))?)?(?:[+-]\d{2}:\d{2}(?::\d{2}(?:\.\d{6})?)?)?)?$"
)


class _Py310Datetime(dt.datetime):
    @classmethod
    def fromisoformat(cls, date_string: str) -> dt.datetime:
        if not isinstance(date_string, str) or not _PY310_ISO_RE.fullmatch(date_string):
            raise ValueError(f"Invalid isoformat string (Python 3.10): {date_string!r}")
        return super().fromisoformat(date_string)


def _py310_dt_proxy():
    return SimpleNamespace(
        datetime=_Py310Datetime,
        timezone=dt.timezone,
        timedelta=dt.timedelta,
        tzinfo=dt.tzinfo,
    )


def _assert_schema_exit(fn, label: str) -> None:
    buf = io.StringIO()
    with contextlib.redirect_stderr(buf):
        try:
            fn()
        except SystemExit as exc:
            assert exc.code == 6, (
                f"{label}: expected exit code 6 (schema failure), got {exc.code!r}; "
                f"stderr={buf.getvalue().strip()!r}"
            )
            return
        except Exception as exc:  # noqa: BLE001
            raise AssertionError(f"{label}: expected SystemExit(6), got {type(exc).__name__}: {exc}") from exc
    raise AssertionError(f"{label}: expected SystemExit(6), but call succeeded")


def _load_fixture_bytes(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def test_nz_timezone_and_py310_iso() -> None:
    # Summer (NZDT, UTC+13) and winter (NZST, UTC+12) under strict Python 3.10 fromisoformat rules
    with patch.object(cli, "dt", _py310_dt_proxy()):
        assert cli.format_nz_datetime("2026-12-15T12:00:00+00") == "16 Dec 2026, 1:00 AM NZDT", (
            f"summer +00 failed: {cli.format_nz_datetime('2026-12-15T12:00:00+00')!r}"
        )
        assert cli.format_nz_datetime("2026-12-15T12:00:00Z") == "16 Dec 2026, 1:00 AM NZDT", (
            f"summer Z failed: {cli.format_nz_datetime('2026-12-15T12:00:00Z')!r}"
        )
        assert cli.format_nz_datetime("2026-07-15T12:00:00+00:00") == "16 Jul 2026, 12:00 AM NZST", (
            f"winter +00:00 failed: {cli.format_nz_datetime('2026-07-15T12:00:00+00:00')!r}"
        )
        assert cli.format_nz_datetime("2026-12-15T12:00:00.123456+00") == "16 Dec 2026, 1:00 AM NZDT", (
            f"summer frac+00 failed: {cli.format_nz_datetime('2026-12-15T12:00:00.123456+00')!r}"
        )
        assert cli.format_nz_datetime("2026-12-15T12:00:00.5+00") == "16 Dec 2026, 1:00 AM NZDT"
        assert cli.format_nz_datetime("2026-12-15T00:00:00-05") == "15 Dec 2026, 6:00 PM NZDT"
        assert cli.format_nz_datetime("2026-12-13 07:00:00+00") == "13 Dec 2026, 8:00 PM NZDT"
        assert cli.format_nz_datetime("2026-07-15T00:00:00+00") == "15 Jul 2026, 12:00 PM NZST"
        assert cli.format_nz_datetime("2026-07-15") == "15 Jul 2026, 12:00 PM NZST"
        assert cli.format_nz_datetime(None) == "unknown"
        assert cli.format_nz_datetime("") == "unknown"

        # Vessel ETA sorting must parse live +00 offsets cleanly on Python 3.10 (never fall back to inf)
        eta_val = cli.eta_sort_value({"eta": "2026-12-15T12:00:00+00"})
        expected_ts = dt.datetime(2026, 12, 15, 12, 0, tzinfo=dt.timezone.utc).timestamp()
        assert math.isfinite(eta_val) and eta_val == expected_ts, f"eta_sort_value failed: {eta_val!r}"
        assert cli.eta_sort_value({"eta": "2026-12-15T12:00:00.123456+00"}) == expected_ts + 0.123456

        # News sorting must handle +00, Z, and +00:00 under Python 3.10
        news_fixture = json.loads(_load_fixture_bytes("news.json"))
        rows = cli.select_news_rows(news_fixture["articles"])
        assert [r["title"] for r in rows] == [
            "Summer tanker arrivals steady at Marsden Point",
            "Diesel retail margins narrow across North Island",
            "Winter NZ fuel stock review published",
        ]

    # Fallback fixed-offset timezone (when tzdata is absent) still emits NZST cleanly
    fallback_tz = dt.timezone(dt.timedelta(hours=12), name="NZST")
    with patch.object(cli, "NZ_TZ", fallback_tz):
        assert cli.format_nz_datetime("2026-07-15T00:00:00Z") == "15 Jul 2026, 12:00 PM NZST"


def test_fail_closed_empty_malformed_and_wrong_type() -> None:
    fetchers = [
        ("prices", cli.get_fuel_prices),
        ("supply", cli.get_supply_status),
        ("vessels", cli.get_vessels),
        ("risk", cli.get_geopolitical_risk),
        ("news", cli.get_news),
    ]

    # Empty HTTP 200 body, whitespace, malformed JSON, JSON null, and primitives must fail closed (exit 6)
    for raw_label, raw_body in [
        ("empty", b""),
        ("whitespace", b"   \n\t "),
        ("malformed", b"{not valid json"),
        ("null", b"null"),
        ("primitive-int", b"42"),
        ("primitive-str", b'"hello"'),
    ]:
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(raw_body, "application/json", "https://fuelclock.nz/api")):
            for name, fn in fetchers:
                _assert_schema_exit(fn, f"{name} with {raw_label} body")

    # Wrong container types and drifted nested fields must fail closed (exit 6)
    bad_by_endpoint = [
        ("prices", cli.get_fuel_prices, [b"[]", b"{}", b'{"prices": "bad"}', b'{"prices": [1]}']),
        (
            "supply",
            cli.get_supply_status,
            [b"[]", b"{}", b'{"fuelStates": "bad"}', b'{"fuelStates": [1]}', b'{"fuelStates": [], "lowestFuel": "bad"}'],
        ),
        (
            "vessels",
            cli.get_vessels,
            [b"[]", b"{}", b'{"vessels": "bad"}', b'{"vessels": [1]}', b'{"vessels": [], "govOnWaterByFuel": "bad"}'],
        ),
        ("risk", cli.get_geopolitical_risk, [b"{}", b"[1, 2]", b'[{"title": "x", "subMarkets": "bad"}]']),
        ("news", cli.get_news, [b"[]", b"{}", b'{"articles": "bad"}', b'{"articles": [1]}']),
    ]
    for name, fn, payloads in bad_by_endpoint:
        for payload in payloads:
            with patch.object(cli.nzfetch, "fetch_bytes", return_value=(payload, "application/json", "https://fuelclock.nz/api")):
                _assert_schema_exit(fn, f"{name} with wrong-type payload {payload!r}")


def test_non_finite_rejected() -> None:
    # Upstream NaN / Infinity / -Infinity rejected at JSON parse time (exit 6)
    for token in ("NaN", "Infinity", "-Infinity"):
        body = f'{{"prices": [{{"type": "91 Unleaded", "price": {token}}}]}}'.encode("utf-8")
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "application/json", "https://fuelclock.nz/api/fuel-prices")):
            _assert_schema_exit(cli.get_fuel_prices, f"upstream {token}")

    # Direct emit() with non-finite floats must reject in both JSON (allow_nan=False) and text mode
    for bad_val in (float("nan"), float("inf"), float("-inf")):
        _assert_schema_exit(lambda v=bad_val: cli.emit({"price": v}, True, lambda: ""), f"emit json {bad_val}")
        _assert_schema_exit(lambda v=bad_val: cli.emit({"price": v}, False, lambda: "text"), f"emit text {bad_val}")
        _assert_schema_exit(
            lambda v=bad_val: cli.select_price_rows([{"type": "91 Unleaded", "price": v}]),
            f"select_price_rows {bad_val}",
        )


def test_valid_fixtures_end_to_end() -> None:
    fixture_map = {
        "https://fuelclock.nz/api/fuel-prices": _load_fixture_bytes("prices.json"),
        "https://fuelclock.nz/api/fuel-data": _load_fixture_bytes("supply.json"),
        "https://fuelclock.nz/api/vessels": _load_fixture_bytes("vessels.json"),
        "https://fuelclock.nz/api/polymarket": _load_fixture_bytes("risk.json"),
        "https://fuelclock.nz/api/news": _load_fixture_bytes("news.json"),
    }

    def fake_fetch(url: str, **_kwargs):
        assert url in fixture_map, f"unexpected URL: {url}"
        return fixture_map[url], "application/json", url

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=fake_fetch), patch.object(cli, "dt", _py310_dt_proxy()):
        # prices (summer NZDT)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            cli.cmd_prices(argparse.Namespace(fuel=None, json=False))
        rendered_prices = out.getvalue()
        assert "16 Dec 2026, 1:00 AM NZDT" in rendered_prices, rendered_prices
        assert "91 Unleaded" in rendered_prices

        # supply (winter NZST + --below-mso filter)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            cli.cmd_supply(argparse.Namespace(fuel=None, below_mso=True, json=False))
        rendered_supply = out.getvalue()
        assert "16 Jul 2026, 12:00 AM NZST" in rendered_supply, rendered_supply
        assert "Diesel" in rendered_supply
        assert "Petrol" not in rendered_supply

        # vessels (mixed winter NZST + summer NZDT +00 ETAs sorted chronologically)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            cli.cmd_vessels(argparse.Namespace(fuel=None, flagged_only=False, limit=None, json=False))
        rendered_vessels = out.getvalue()
        assert "16 Dec 2026, 1:00 AM NZDT" in rendered_vessels, rendered_vessels
        assert "16 Jul 2026, 12:00 AM NZST" in rendered_vessels, rendered_vessels
        assert rendered_vessels.index("MT WINTER RUNNER") < rendered_vessels.index("MT TASMAN TRADER") < rendered_vessels.index("MV SOUTH STAR")

        # summary --json
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            cli.cmd_summary(argparse.Namespace(json=True))
        summary = json.loads(out.getvalue())
        assert [p["fuel"] for p in summary["prices"]["prices"]] == ["91", "95", "98", "diesel"]
        assert summary["supply"]["belowMSO"] == ["Diesel"]
        assert summary["vessels"]["flaggedCount"] == 1
        assert summary["vessels"]["vessels"][0]["name"] == "MT WINTER RUNNER"

        # watch --json
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            cli.cmd_watch(argparse.Namespace(json=True))
        watch = json.loads(out.getvalue())
        assert watch["risk"]["totalMarkets"] == 2
        assert watch["risk"]["markets"][0]["shortTitle"] == "Hormuz Disruption 2026"
        assert watch["risk"]["fetchedAt"] == "2026-12-15T12:00:00Z"
        assert watch["news"]["totalArticles"] == 3
        assert watch["news"]["articles"][0]["title"] == "Summer tanker arrivals steady at Marsden Point"


def fixture_checks() -> None:
    test_nz_timezone_and_py310_iso()
    test_fail_closed_empty_malformed_and_wrong_type()
    test_non_finite_rejected()
    test_valid_fixtures_end_to_end()


if __name__ == "__main__":
    fixture_checks()
    raise SystemExit(run_contract_test(SKILL))
