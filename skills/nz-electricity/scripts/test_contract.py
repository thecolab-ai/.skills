#!/usr/bin/env python3
"""Deterministic repository contract and regression tests for nz-electricity."""
from __future__ import annotations

import datetime as dt
import io
import json
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = SKILL_DIR.parents[1]
sys.path.insert(0, str(REPO_ROOT / "lib"))
sys.path.insert(0, str(SKILL_DIR / "scripts"))

from contract_test import run_contract_test  # noqa: E402
import cli  # noqa: E402


def test_demand_url_omits_y6_and_defaults_to_nz_date() -> None:
    url = cli.demand_report_url(dt.date(2026, 5, 22), dt.date(2026, 5, 22), "NZ")
    assert "_rsdr=Y6" not in url, url
    assert "DateFrom=20260522" in url and "DateTo=20260522" in url, url

    # On an NZ morning (2026-05-22 08:00 NZST = 2026-05-21 20:00 UTC), default --from/--to must be 2026-05-22.
    fake_now = dt.datetime(2026, 5, 21, 20, 0, tzinfo=dt.timezone.utc)

    class FakeDateTime(dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return fake_now.astimezone(tz) if tz is not None else fake_now.replace(tzinfo=None)

    captured: dict[str, str] = {}

    def fake_fetch(u: str):
        captured["url"] = u
        return [], u

    out = io.StringIO()
    args = cli.build_parser().parse_args(["demand", "--json"])
    with mock.patch.object(cli.dt, "datetime", FakeDateTime), \
            mock.patch.object(cli, "fetch_report_csv_rows", side_effect=fake_fetch), \
            redirect_stdout(out):
        cli.cmd_demand(args)
    payload = json.loads(out.getvalue())
    assert payload["from"] == "2026-05-22" and payload["to"] == "2026-05-22", payload
    assert "DateFrom=20260522" in captured["url"], captured


def test_powerco_and_unison_include_all_filtering() -> None:
    powerco_payload = {
        "features": [
            {"attributes": {"planned_outage": 1, "suburb": "Te Aro", "objectid": 1}},
            {"attributes": {"planned_outage": 0, "suburb": "Kelburn", "objectid": 2}},
        ]
    }
    with mock.patch.object(cli, "request_url_json", return_value=powerco_payload):
        current_only = cli.fetch_powerco_outages(include_all=False)
        all_rows = cli.fetch_powerco_outages(include_all=True)
    assert [r["status"] for r in current_only] == ["current"], current_only
    assert sorted(r["status"] for r in all_rows) == ["current", "planned"], all_rows

    unison_payload = [
        {"outageState": "Recent", "outageID": "R1"},
        {"outageState": "Planned", "outageID": "P1"},
        {"outageState": "Current", "outageID": "C1"},
        {"outageState": "Cancelled", "outageID": "X1"},
        {"outageState": "Completed", "outageID": "D1"},
    ]
    with mock.patch.object(cli, "request_url_json", return_value=unison_payload):
        unison_default = cli.fetch_unison_outages(include_all=False)
        unison_all = cli.fetch_unison_outages(include_all=True)
    assert [r["status"] for r in unison_default] == ["current"], unison_default
    assert sorted(r["status"] for r in unison_all) == ["current", "planned", "recent"], unison_all


def test_outages_and_prices_fail_closed_when_all_upstreams_fail() -> None:
    # Outages: all companies fail -> non-zero exit 5.
    out = io.StringIO()
    args = cli.build_parser().parse_args(["outages", "--company", "powerco", "--json"])
    with mock.patch.object(cli, "fetch_company_outages", return_value=([], "Powerco: timeout (timed out)")), \
            redirect_stdout(out):
        try:
            cli.cmd_outages(args)
            raise AssertionError("expected non-zero exit when all outage upstreams fail")
        except SystemExit as exc:
            assert exc.code == 5, exc.code
    payload = json.loads(out.getvalue())
    assert payload["count"] == 0 and len(payload["errors"]) == 1

    # Partial failure (1 company succeeds with 0 active outages, 1 fails) -> still exits 0.
    def partial_fetch(key: str, include_all: bool):
        if key == "powerco":
            return [], "Powerco: timeout"
        return [], None

    out = io.StringIO()
    args_all = cli.build_parser().parse_args(["outages", "--json"])
    with mock.patch.object(cli, "fetch_company_outages", side_effect=partial_fetch), redirect_stdout(out):
        cli.cmd_outages(args_all)
    assert json.loads(out.getvalue())["errors"] == ["Powerco: timeout"]

    # Prices: all upstream CSV fetches fail -> non-zero exit 5.
    err = io.StringIO()
    price_args = cli.build_parser().parse_args(["prices", "--node", "BEN2201", "--from", "2026-05-20", "--to", "2026-05-20", "--json"])
    with mock.patch.object(cli, "try_csv_rows", return_value=([], None)), redirect_stderr(err):
        try:
            cli.cmd_prices(price_args)
            raise AssertionError("expected non-zero exit when all price CSVs fail")
        except SystemExit as exc:
            assert exc.code == 5, exc.code


# ---------------------------------------------------------------------------
# Transport-level regression rows (Hawk r2 #444). Every case patches only
# nzfetch.fetch_bytes, so the real request/parse/emit path is exercised.

FAKE_NOW_UTC = dt.datetime(2026, 12, 14, 18, 30, tzinfo=dt.timezone.utc)  # 2026-12-15 07:30 NZDT


class _FakeDateTime(dt.datetime):
    @classmethod
    def now(cls, tz=None):
        return FAKE_NOW_UTC.astimezone(tz) if tz is not None else FAKE_NOW_UTC.replace(tzinfo=None)


def _run(argv: list[str], route) -> tuple[int, str, str, list[str]]:
    """Run the CLI with a fake transport. route(url) returns bytes or raises."""
    seen: list[str] = []

    def fake_fetch_bytes(url, **_kw):
        seen.append(url)
        return route(url), "text/plain", url

    out, err = io.StringIO(), io.StringIO()
    rc = 0
    with mock.patch.object(cli.nzfetch, "fetch_bytes", side_effect=fake_fetch_bytes), \
            mock.patch.object(cli.dt, "datetime", _FakeDateTime), \
            redirect_stdout(out), redirect_stderr(err):
        try:
            rc = cli.main(argv)
        except SystemExit as exc:
            rc = exc.code if isinstance(exc.code, int) else 1
    assert "Traceback" not in err.getvalue(), err.getvalue()
    return rc, out.getvalue(), err.getvalue(), seen


def _fail_503(url):
    raise cli.nzfetch.FetchError(f"HTTP 503 Service Unavailable for {url}")


def _demand_csv(*rows: tuple[str, str]) -> bytes:
    lines = ["Demand trends report", "", "Period start,Period end,Region ID,Region,Demand (GWh),Demand ($)"]
    for i, (gwh, dollars) in enumerate(rows):
        lines.append(f"03/11/2026 00:{i * 30 % 60:02d}:00,03/11/2026 00:{(i * 30 + 29) % 60:02d}:59,NZ,New Zealand,{gwh},{dollars}")
    return ("\n".join(lines) + "\n").encode()


def _price_csv(*rows: tuple[str, str, str, str]) -> bytes:
    lines = ["TradingDate,TradingPeriod,PointOfConnection,DollarsPerMegawattHour"]
    lines += [",".join(f'"{c}"' if "," in c else c for c in row) for row in rows]
    return ("\n".join(lines) + "\n").encode()


def _spot_json(price: str) -> bytes:
    return (
        '{"items":[{"timestamp":"2026-12-15T07:30:00","trading_period":16,'
        '"grid_zone_id":1,"grid_zone_name":"Northland","price":' + price + "}]}"
    ).encode()


POWERCO_JSON = json.dumps({
    "features": [
        {"attributes": {"planned_outage": 0, "suburb": "Te Aro", "objectid": 1}},
        {"attributes": {"planned_outage": 1, "suburb": "Kelburn", "objectid": 2}},
    ]
}).encode()

UNISON_JSON = json.dumps([
    {"outageState": "Current", "outageID": "U1"},
    {"outageState": "Recent", "outageID": "U2"},
    {"outageState": "Planned", "outageID": "U3"},
    {"outageState": "Completed", "outageID": "U4"},
]).encode()


def _only(host: str, body: bytes):
    def route(url):
        if host in url:
            return body
        return _fail_503(url)
    return route


def test_non_finite_upstream_values_exit_6() -> None:
    # Failing inputs from the review: each was an uncaught ValueError traceback (exit 1).
    nan_prices = _price_csv(("2026-11-03", "1", "OTA2201", "NaN"), ("2026-11-03", "2", "OTA2201", "99.25"))
    for argv, route in [
        (["prices", "--node", "OTA2201", "--from", "2026-11-03", "--json"], lambda u: nan_prices),
        (["demand", "--json"], lambda u: _demand_csv(("inf", "100"), ("1.5", "200"))),
        (["spot", "--json"], lambda u: _spot_json("1e999")),
        # Nearby: human output, negative infinity, non-finite in a secondary column.
        (["prices", "--node", "OTA2201", "--from", "2026-11-03"], lambda u: _price_csv(("2026-11-03", "1", "OTA2201", "-inf"))),
        (["demand", "--from", "2026-11-03", "--json"], lambda u: _demand_csv(("1.5", "Infinity"))),
        (["spot"], lambda u: _spot_json("-1e999")),
        # Overflowing literal inside an outage feed: every company fails as schema -> 6.
        (["outages", "--company", "unison", "--json"], lambda u: b'[{"outageState":"Current","outageID":"U1","customersOff":1e999}]'),
    ]:
        rc, out, err, _ = _run(argv, route)
        assert rc == 6, (argv, rc, out, err)
        assert "nan" not in out.lower() and "infinity" not in out.lower(), (argv, out)

    # emit backstop: finite inputs whose derived value overflows still fail closed (both modes).
    for argv in (["demand", "--from", "2026-11-03", "--json"], ["demand", "--from", "2026-11-03"]):
        rc, out, err, _ = _run(argv, lambda u: _demand_csv(("1e308", "1"), ("1e308", "1")))
        assert rc == 6 and out == "", (argv, rc, out, err)
        assert "schema failure" in err, err


def test_review_probe_rows_still_pass() -> None:
    # Row 1: demand --from 2026-11-03 drops _rsdr=Y6 and returns both rows.
    rc, out, _, seen = _run(["demand", "--from", "2026-11-03", "--json"], lambda u: _demand_csv(("1.5", "100"), ("1.25", "90")))
    assert rc == 0 and "_rsdr" not in seen[0] and json.loads(out)["count"] == 2, (rc, out, seen)
    # Row 2: no dates at 07:30 NZDT -> NZ date, not UTC date.
    rc, out, _, seen = _run(["demand", "--json"], lambda u: _demand_csv(("1.5", "100")))
    assert rc == 0 and json.loads(out)["from"] == "2026-12-15" and "DateFrom=20261215" in seen[0], (out, seen)
    # Row 3 / 8: Powerco current-only by default, both with --all.
    rc, out, _, _ = _run(["outages", "--company", "powerco", "--json"], lambda u: POWERCO_JSON)
    assert rc == 0 and [o["status"] for o in json.loads(out)["outages"]] == ["current"], out
    rc, out, _, _ = _run(["outages", "--company", "powerco", "--all", "--json"], lambda u: POWERCO_JSON)
    assert rc == 0 and json.loads(out)["count"] == 2, out
    # Row 4 / 9: Unison --all keeps Recent, drops Completed; default is Current only.
    rc, out, _, _ = _run(["outages", "--company", "unison", "--all", "--json"], lambda u: UNISON_JSON)
    assert rc == 0 and sorted(o["outage_id"] for o in json.loads(out)["outages"]) == ["U1", "U2", "U3"], out
    rc, out, _, _ = _run(["outages", "--company", "unison", "--json"], lambda u: UNISON_JSON)
    assert rc == 0 and [o["outage_id"] for o in json.loads(out)["outages"]] == ["U1"], out
    # Row 5: all nine companies 503 -> exit 5, JSON with errors still printed.
    rc, out, _, _ = _run(["outages", "--json"], _fail_503)
    payload = json.loads(out)
    assert rc == 5 and payload["count"] == 0 and len(payload["errors"]) == 9, (rc, payload)
    # Row 6: every price CSV 404 -> exit 5.
    rc, _, err, _ = _run(["prices", "--node", "OTA2201", "--from", "2026-10-02", "--json"], _fail_503)
    assert rc == 5 and "failed to retrieve any EMI energy price files" in err, (rc, err)
    # Row 7: lowercase node, month file.
    prices_csv = _price_csv(("2026-11-03", "1", "OTA2201", "120.5"), ("2026-11-03", "2", "OTA2201", "99.25"),
                            ("2026-11-03", "1", "BEN2201", "50"))
    rc, out, _, _ = _run(["prices", "--node", "ota2201", "--from", "2026-11-03", "--json"], lambda u: prices_csv)
    summary = json.loads(out)["summary"]
    assert rc == 0 and summary["min"] == 99.25 and summary["max"] == 120.5, (rc, out)
    # Row 10: only Powerco up -> exit 0, 1 current outage, 8 errors.
    rc, out, _, _ = _run(["outages", "--json"], _only("powerco", POWERCO_JSON))
    payload = json.loads(out)
    assert rc == 0 and payload["count"] == 1 and len(payload["errors"]) == 8, (rc, payload)
    # Row 11: demand --from/--to --region nz; spot.
    rc, out, _, _ = _run(["demand", "--from", "2026-11-03", "--to", "2026-11-03", "--region", "nz", "--json"],
                         lambda u: _demand_csv(("1.5", "100")))
    assert rc == 0 and json.loads(out)["count"] == 1, out
    rc, out, _, _ = _run(["spot", "--json"], lambda u: _spot_json("123.45"))
    assert rc == 0 and json.loads(out)["prices"][0]["dollars_per_mwh"] == 123.45, out
    # Row 12: all companies Blocked -> exit 4.
    def blocked(url):
        raise cli.nzfetch.Blocked(f"blocked by bot protection at {url}")
    rc, _, _, _ = _run(["outages", "--json"], blocked)
    assert rc == 4, rc
    # Row 13: Unison returns HTML -> exit 6.
    rc, _, _, _ = _run(["outages", "--company", "unison", "--json"], lambda u: b"<html><body>maintenance</body></html>")
    assert rc == 6, rc
    # Row 14: EM6 JSON NaN constant -> exit 6.
    rc, out, _, _ = _run(["spot", "--json"], lambda u: _spot_json("NaN"))
    assert rc == 6 and out == "", (rc, out)


def test_nearby_valid_numeric_inputs() -> None:
    # Thousands separators, negative prices, and human output keep working.
    csv_body = _price_csv(("2026-11-03", "1", "OTA2201", "1,234.5"), ("2026-11-03", "2", "OTA2201", "-0.01"))
    rc, out, _, _ = _run(["prices", "--node", "OTA2201", "--from", "2026-11-03", "--json"], lambda u: csv_body)
    summary = json.loads(out)["summary"]
    assert rc == 0 and summary["max"] == 1234.5 and summary["min"] == -0.01, out
    rc, out, _, _ = _run(["demand", "--from", "2026-11-03"], lambda u: _demand_csv(("1.5", "1,000"), ("", "5")))
    assert rc == 0 and out.strip(), (rc, out)
    rc, out, _, _ = _run(["spot"], lambda u: _spot_json("1e2"))
    assert rc == 0 and "Northland" in out, (rc, out)


def main() -> int:
    rc = run_contract_test(SKILL_DIR)
    if rc != 0:
        return rc
    test_demand_url_omits_y6_and_defaults_to_nz_date()
    test_powerco_and_unison_include_all_filtering()
    test_outages_and_prices_fail_closed_when_all_upstreams_fail()
    test_non_finite_upstream_values_exit_6()
    test_review_probe_rows_still_pass()
    test_nearby_valid_numeric_inputs()
    print("[PASS] nz-electricity demand, NZ date, Powerco/Unison filters, and fail-closed contract tests")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
