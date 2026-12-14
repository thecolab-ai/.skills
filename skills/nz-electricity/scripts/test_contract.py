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


def main() -> int:
    rc = run_contract_test(SKILL_DIR)
    if rc != 0:
        return rc
    test_demand_url_omits_y6_and_defaults_to_nz_date()
    test_powerco_and_unison_include_all_filtering()
    test_outages_and_prices_fail_closed_when_all_upstreams_fail()
    print("[PASS] nz-electricity demand, NZ date, Powerco/Unison filters, and fail-closed contract tests")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
