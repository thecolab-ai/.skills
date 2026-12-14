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


def _run_cli(argv: list[str], bodies: dict[str, bytes]) -> tuple[object, str, str]:
    """Run cli.main offline. Returns (exit_code, stdout, stderr); an uncaught
    exception is reported as exit code 'traceback:<Type>'."""

    def fake_fetch(url: str, **_kwargs):
        path = url[len(cli.BASE_URL):]
        assert path in bodies, f"unexpected URL: {url}"
        return bodies[path], "application/json", url

    out, err = io.StringIO(), io.StringIO()
    code: object = 0
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=fake_fetch), \
            contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = cli.main(argv)
        except SystemExit as exc:
            code = exc.code
        except Exception as exc:  # noqa: BLE001
            code = f"traceback:{type(exc).__name__}"
    return code, out.getvalue(), err.getvalue()


def test_review_478_numeric_fields_and_probe_rows() -> None:
    """Hawk review #478: wrong-type/null numeric row fields must exit 6, never a
    traceback, and every probe row that passed must keep its behaviour."""
    fx = {
        "/api/fuel-prices": _load_fixture_bytes("prices.json"),
        "/api/fuel-data": _load_fixture_bytes("supply.json"),
        "/api/vessels": _load_fixture_bytes("vessels.json"),
        "/api/polymarket": _load_fixture_bytes("risk.json"),
        "/api/news": _load_fixture_bytes("news.json"),
    }
    V, P, S, R, N = "/api/vessels", "/api/fuel-prices", "/api/fuel-data", "/api/polymarket", "/api/news"
    html_502 = b"<html><body><h1>502 Bad Gateway</h1></body></html>"
    # (label, argv, endpoint, body, expected exit code, substring expected in stdout or None)
    rows = [
        # --- failing rows from the review (traceback on d1ccf6a) ---
        ("vessels cargoML null", ["vessels"], V, b'{"vessels":[{"name":"X","cargoML":null}]}', 6, None),
        ("vessels cargoML null json", ["vessels", "--json"], V, b'{"vessels":[{"name":"X","cargoML":null}]}', 6, None),
        ("vessels cargoML str", ["vessels"], V, b'{"vessels":[{"name":"X","cargoML":"42"}]}', 6, None),
        ("prices price null text", ["prices"], P, b'{"prices":[{"type":"91","price":null}]}', 6, None),
        ("prices price str text", ["prices"], P, b'{"prices":[{"type":"91","price":"2.9"}]}', 6, None),
        ("risk volume str", ["risk"], R, b'[{"volume":"x"},{"volume":3}]', 6, None),
        ("risk volume str json", ["risk", "--json"], R, b'[{"volume":"x"},{"volume":3}]', 6, None),
        # --- nearby wrong-type rows (own additions) ---
        ("vessels cargoML bool", ["vessels"], V, b'{"vessels":[{"name":"X","cargoML":true}]}', 6, None),
        ("vessels progressPct str", ["vessels"], V, b'{"vessels":[{"name":"X","progressPct":"50"}]}', 6, None),
        ("prices stationCount str", ["prices"], P, b'{"prices":[{"type":"91","price":2.9,"stationCount":"12"}]}', 6, None),
        ("supply currentDays null", ["supply"], S, b'{"fuelStates":[{"fuelType":"petrol","currentDays":null}]}', 6, None),
        ("supply lowestFuel gap str", ["supply"], S, b'{"fuelStates":[],"lowestFuel":{"label":"D","currentDays":"x"}}', 6, None),
        ("supply countdownHours str", ["supply"], S, b'{"fuelStates":[],"countdownHours":"12"}', 6, None),
        ("risk probability null", ["risk"], R, b'[{"title":"t","probability":null,"volume":1}]', 6, None),
        ("risk subMarket probability str", ["risk"], R, b'[{"title":"t","volume":1,"subMarkets":[{"label":"a","probability":"x"}]}]', 6, None),
        ("vessels gov str", ["vessels"], V, b'{"vessels":[],"govOnWaterByFuel":{"petrol":"6"}}', 6, None),
        # --- passing probe rows from the review (must stay as they are) ---
        ("vessels empty body", ["vessels"], V, b"", 6, None),
        ("vessels null", ["vessels"], V, b"null", 6, None),
        ("vessels list", ["vessels"], V, b"[]", 6, None),
        ("vessels empty obj", ["vessels"], V, b"{}", 6, None),
        ("vessels empty list ok", ["vessels"], V, b'{"vessels":[]}', 0, "No vessels matched"),
        ("vessels html 502", ["vessels"], V, html_502, 6, None),
        ("vessels cargoML NaN", ["vessels"], V, b'{"vessels":[{"name":"X","cargoML":NaN}]}', 6, None),
        ("vessels cargoML 1e999", ["vessels"], V, b'{"vessels":[{"name":"X","cargoML":1e999}]}', 6, None),
        ("vessels str container", ["vessels"], V, b'{"vessels":"none"}', 6, None),
        ("supply lowestFuel str", ["supply"], S, b'{"fuelStates":[],"lowestFuel":"x"}', 6, None),
        ("risk empty body", ["risk"], R, b"", 6, None),
        ("risk empty obj", ["risk"], R, b"{}", 6, None),
        ("news empty body", ["news"], N, b"", 6, None),
        ("news list", ["news"], N, b"[]", 6, None),
        ("news mixed +00/Z limit 1", ["news", "--limit", "1"], N, fx[N], 0, "Summer tanker arrivals steady"),
        # --- nearby valid rows (own additions) ---
        ("vessels progressPct null ok", ["vessels"], V, b'{"vessels":[{"name":"X","cargoML":0,"progressPct":null}]}', 0, "cargo 0.0 ML"),
        ("vessels cargoML missing ok", ["vessels", "--json"], V, b'{"vessels":[{"name":"X"}]}', 0, '"cargoML": 0.0'),
        ("prices int price ok", ["prices"], P, b'{"prices":[{"type":"91","price":3}]}', 0, "$3.000/L"),
        ("risk liquidity null ok", ["risk"], R, b'[{"title":"t","probability":0.5,"volume":3,"liquidity":null}]', 0, "$3 volume"),
        # re-check #478: stationCount null means "not reported", never a schema failure
        ("prices stationCount null ok", ["prices"], P, b'{"prices":[{"type":"91","price":2.9,"stationCount":null}]}', 0, "$2.900/L"),
        ("prices stationCount null json ok", ["prices", "--json"], P, b'{"prices":[{"type":"91","price":2.9,"stationCount":null}]}', 0, '"stationCount": null'),
        ("supply countdownHours null ok", ["supply"], S, b'{"fuelStates":[],"countdownHours":null}', 0, "Countdown: unknown"),
    ]
    failures = []
    for label, argv, endpoint, body, want_code, want_out in rows:
        code, out, err = _run_cli(argv, {endpoint: body})
        if code != want_code:
            failures.append(f"{label}: exit {code!r} != {want_code} (stderr={err.strip()!r})")
        elif want_code == 6 and "fuelclock-nz:" not in err:
            failures.append(f"{label}: exit 6 without a clear stderr message")
        elif want_out is not None and want_out not in out:
            failures.append(f"{label}: {want_out!r} not in stdout {out!r}")
    if not failures:
        # news --limit 1 must be the single newest article only
        _code, out, _err = _run_cli(["news", "--limit", "1"], {N: fx[N]})
        if "Diesel retail margins" in out:
            failures.append("news --limit 1 returned more than the newest article")

    # re-check #478: summary with a valid price row and stationCount null renders
    fx_null_count = dict(fx)
    fx_null_count[P] = b'{"prices":[{"type":"91","price":2.69,"stationCount":null}]}'
    for argv in (["summary"], ["summary", "--json"]):
        code, out, err = _run_cli(argv, fx_null_count)
        if code != 0 or ("2.690" not in out and "2.69" not in out):
            failures.append(f"summary stationCount null {argv}: exit {code!r}, out={out[:160]!r}, err={err.strip()!r}")

    # valid fixtures, text mode: summary, vessels, watch (with NZDT labels)
    for argv in (["summary"], ["vessels"], ["watch"]):
        code, out, err = _run_cli(argv, fx)
        if code != 0 or "NZDT" not in out:
            failures.append(f"valid fixture {argv}: exit {code!r}, out={out[:120]!r}, err={err.strip()!r}")

    # fmt rows from the probe table (host Python, real zoneinfo)
    fmt_rows = [
        ("2026-12-15T12:00:00Z", "16 Dec 2026, 1:00 AM NZDT"),
        ("2026-04-04T12:59:59Z", "5 Apr 2026, 1:59 AM NZDT"),
        ("2026-04-04T13:00:00Z", "5 Apr 2026, 2:00 AM NZDT"),
        ("2026-04-04T14:00:00Z", "5 Apr 2026, 2:00 AM NZST"),
        ("2026-09-26T13:59:59Z", "27 Sep 2026, 1:59 AM NZST"),
        ("2026-09-26T14:00:00Z", "27 Sep 2026, 3:00 AM NZDT"),
        ("2026-12-15T12:00:00+00:00", "16 Dec 2026, 1:00 AM NZDT"),
        ("2026-12-16T01:00:00+13:00", "16 Dec 2026, 1:00 AM NZDT"),
        ("2026-12-15T12:00:00", "16 Dec 2026, 1:00 AM NZDT"),
        ("garbage", "garbage"),
        ("2026-02-30T00:00:00Z", "2026-02-30T00:00:00Z"),
    ]
    with patch.object(cli, "dt", _py310_dt_proxy()):
        fmt_rows_310 = [
            ("2026-12-15T12:00:00+00", "16 Dec 2026, 1:00 AM NZDT"),
            ("2026-12-16T01:00:00+1300", "16 Dec 2026, 1:00 AM NZDT"),
            ("2026-12-15T12:00:00.123456789+00", "16 Dec 2026, 1:00 AM NZDT"),
            ("2026-12-15T12:00:00.12Z", "16 Dec 2026, 1:00 AM NZDT"),
            ("2026-12-16T01:00:00+13:00", "16 Dec 2026, 1:00 AM NZDT"),
        ]
        for raw, want in fmt_rows_310:
            got = cli.format_nz_datetime(raw)
            if got != want:
                failures.append(f"fmt(3.10) {raw!r}: {got!r} != {want!r}")
        if not math.isfinite(cli.eta_sort_value({"eta": "2026-12-15T12:00:00+00"})):
            failures.append("eta_sort_value(+00) under 3.10 is not finite")
    for raw, want in fmt_rows:
        got = cli.format_nz_datetime(raw)
        if got != want:
            failures.append(f"fmt {raw!r}: {got!r} != {want!r}")
    if cli.eta_sort_value({"eta": "garbage"}) != float("inf"):
        failures.append("eta_sort_value(garbage) should be inf")

    assert not failures, "review #478 regression failures:\n  " + "\n  ".join(failures)


def test_review_478_transport_exit_codes() -> None:
    """Review #478 nit 1: blocked (403/429/WAF) exits 4, transport failures
    (URLError, timeout, 5xx) exit 5, both with a stderr message and no traceback."""
    import email.message
    import os
    import urllib.error

    def http_error(code: int):
        headers = email.message.Message()
        if code == 429:
            headers["Retry-After"] = "30"
        return urllib.error.HTTPError("https://fuelclock.nz/api/vessels", code, "err", headers, None)

    # Raised from urlopen, so the real nzfetch.fetch_bytes classification is exercised.
    urlopen_rows = [
        ("HTTP 403", http_error(403), 4),
        ("HTTP 429", http_error(429), 4),
        ("HTTP 406 WAF", http_error(406), 4),
        ("HTTP 503", http_error(503), 5),
        ("HTTP 500", http_error(500), 5),
        ("HTTP 502", http_error(502), 5),
        ("URLError", urllib.error.URLError("name resolution failed"), 5),
        ("socket timeout", TimeoutError("timed out"), 5),
        ("connection reset", ConnectionResetError("reset by peer"), 5),
    ]
    # Raised straight from fetch_bytes (typed errors from the shared fetch layer).
    fetch_rows = [
        ("Blocked", cli.nzfetch.Blocked("blocked after 1 attempt(s)"), 4),
        ("RateLimited", cli.nzfetch.RateLimited("rate-limited", retry_after="30"), 4),
        ("FetchError", cli.nzfetch.FetchError("unavailable after 1 attempt(s)"), 5),
        ("TimeoutError", TimeoutError("timed out"), 5),
        ("OSError", OSError("network unreachable"), 5),
    ]
    failures = []
    env = {k: v for k, v in os.environ.items() if k not in ("FETCH_PROXY", "PROXY_RETRIES")}
    for argv in (["vessels"], ["prices", "--json"], ["watch"]):
        for label, exc, want in urlopen_rows + fetch_rows:
            err = io.StringIO()
            code: object = 0
            if (label, exc, want) in fetch_rows:
                target = patch.object(cli.nzfetch, "fetch_bytes", side_effect=exc)
            else:
                target = patch.object(cli.nzfetch.urllib.request, "urlopen", side_effect=exc)
            with target, patch.dict(os.environ, env, clear=True), \
                    contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
                try:
                    code = cli.main(argv)
                except SystemExit as e:
                    code = e.code
                except Exception as e:  # noqa: BLE001
                    code = f"traceback:{type(e).__name__}"
            if code != want:
                failures.append(f"{argv} {label}: exit {code!r} != {want} (stderr={err.getvalue().strip()!r})")
            elif not err.getvalue().startswith("fuelclock-nz: ") or "Traceback" in err.getvalue():
                failures.append(f"{argv} {label}: unclear stderr {err.getvalue()!r}")
    assert not failures, "review #478 transport exit-code failures:\n  " + "\n  ".join(failures)


def fixture_checks() -> None:
    test_nz_timezone_and_py310_iso()
    test_fail_closed_empty_malformed_and_wrong_type()
    test_non_finite_rejected()
    test_valid_fixtures_end_to_end()
    test_review_478_numeric_fields_and_probe_rows()
    test_review_478_transport_exit_codes()


if __name__ == "__main__":
    fixture_checks()
    raise SystemExit(run_contract_test(SKILL))
