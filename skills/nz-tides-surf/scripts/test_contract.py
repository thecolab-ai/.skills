#!/usr/bin/env python3
"""Deterministic repository and parser contract test for nz-tides-surf."""
from __future__ import annotations

import contextlib
import datetime as dt
import io
import json
import sys
from pathlib import Path
from unittest import mock

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from contract_test import audit_skill  # noqa: E402
import cli  # noqa: E402


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def run_parser_tests() -> None:
    # 1. Offset/secondary port with empty prediction_file must fail cleanly with reference_port advice (not fetch a 404 CSV).
    offset_port = {"name": "Piha", "prediction_file": "", "reference_port": "Anawhata"}
    fetch_called = False

    def fail_if_called(*args, **kwargs):
        nonlocal fetch_called
        fetch_called = True
        return "", ""

    with mock.patch.object(cli, "request_text", side_effect=fail_if_called):
        failed = False
        err_msg = ""
        try:
            cli.fetch_linz_tides(offset_port, dt.date(2026, 12, 15), 1)
        except (SystemExit, Exception) as exc:
            failed = True
            err_msg = str(exc)
    require(failed and not fetch_called, f"offset port should fail before HTTP fetch (fetch_called={fetch_called}, err={err_msg!r})")

    # 2. best-break --date 5 days ahead must request enough forecast days (not hardcoded 3).
    requested_days: list[int] = []
    today = dt.date(2026, 12, 15)
    target = today + dt.timedelta(days=5)

    def fake_surf_payload(name: str, days: int):
        requested_days.append(days)
        rows = [
            {
                "date": (today + dt.timedelta(days=offset)).isoformat(),
                "time_local": "07:00",
                "hour_nz": 7,
                "rating": 7.5,
                "wave_m": 1.4,
                "swell_period_s": 12.0,
            }
            for offset in range(days)
        ]
        return {
            "spot": name,
            "slug": name,
            "known_region": "auckland",
            "linz_tide_port": "Anawhata",
            "source_url": f"{cli.SWELLMAP_SITE}/surfing/new-zealand/piha",
            "forecast": rows,
        }

    args = cli.build_parser().parse_args(["best-break", "--region", "auckland", "--date", target.isoformat(), "--json"])
    out_payloads: list[dict] = []
    with mock.patch.object(cli, "nz_today", return_value=today):
        with mock.patch.object(cli, "surf_payload", side_effect=fake_surf_payload):
            with mock.patch.object(cli, "emit", side_effect=lambda data, *_: out_payloads.append(data)):
                cli.cmd_best_break(args)
    require(all(d >= 6 for d in requested_days), f"best-break requested too few days for +5d date: {requested_days}")
    require(out_payloads and out_payloads[0]["best"] is not None, f"best-break returned best=None for +5d date: {out_payloads}")
    require(out_payloads[0].get("status") == "ok" and out_payloads[0].get("fetched_count") == 5, f"unexpected ok status/counts: {out_payloads[0]!r}")

    # 3. best-break must fail closed (non-zero / exception) when all breaks fail, and record real error text (not '1').
    with mock.patch.object(cli, "nz_today", return_value=today):
        with mock.patch.object(cli, "surf_payload", side_effect=lambda *a, **k: cli.die("network error: swellmap timed out")):
            failed = False
            exc_text = ""
            try:
                cli.cmd_best_break(args)
            except (SystemExit, Exception) as exc:
                failed = True
                exc_text = str(exc)
    require(failed, "best-break exited 0 even when 100% of breaks failed")
    require("all 5 break forecast fetch(es) failed" in exc_text, f"best-break total failure count wrong: {exc_text!r}")
    require("swellmap timed out" in exc_text, f"best-break dropped error details: {exc_text!r}")

    # 4. best-break partial failure: 1 successful fetch with no target-date samples + 4 failed peers
    # must NOT be reported as a total fetch failure ("all 4 break forecast fetch(es) failed").
    def one_empty_rest_fail(name: str, days: int):
        if name == "piha":
            return {
                "spot": "Piha",
                "slug": "piha",
                "known_region": "auckland",
                "linz_tide_port": "Anawhata",
                "source_url": f"{cli.SWELLMAP_SITE}/surfing/new-zealand/piha",
                "forecast": [
                    {
                        "date": today.isoformat(),
                        "time_local": "07:00",
                        "hour_nz": 7,
                        "rating": 7.0,
                        "wave_m": 1.2,
                        "swell_period_s": 11.0,
                    }
                ],
            }
        cli.die("upstream unavailable")

    partial_payloads: list[dict] = []
    with mock.patch.object(cli, "nz_today", return_value=today):
        with mock.patch.object(cli, "surf_payload", side_effect=one_empty_rest_fail):
            with mock.patch.object(cli, "emit", side_effect=lambda data, *_: partial_payloads.append(data)):
                cli.cmd_best_break(args)
    require(len(partial_payloads) == 1, f"expected emitted partial-failure payload, got: {partial_payloads}")
    partial = partial_payloads[0]
    require(partial.get("status") == "partial_failure_no_forecast", f"unexpected status: {partial!r}")
    require(partial.get("total_breaks") == 5, f"expected total_breaks=5: {partial!r}")
    require(partial.get("fetched_count") == 1, f"expected fetched_count=1: {partial!r}")
    require(partial.get("failed_count") == 4, f"expected failed_count=4: {partial!r}")
    require(partial.get("no_forecast_breaks") == ["Piha"], f"expected no_forecast_breaks=['Piha']: {partial!r}")
    require(partial.get("best") is None and partial.get("contenders") == [], f"expected no contenders: {partial!r}")
    require(len(partial.get("errors") or []) == 4, f"expected 4 peer errors: {partial!r}")

    rendered = io.StringIO()
    with contextlib.redirect_stdout(rendered):
        cli.print_best_break(partial)
    text_out = rendered.getvalue()
    require("1 of 5" in text_out and "4 of 5 failed" in text_out, f"text output missing partial counts: {text_out!r}")
    require("all 4" not in text_out.lower(), f"text output falsely claimed total failure: {text_out!r}")

    # 4b. best-break when all fetches succeed with no target-date samples reports no_forecast_for_date.
    def all_empty(name: str, days: int):
        return {
            "spot": name,
            "slug": name,
            "known_region": "auckland",
            "linz_tide_port": "Anawhata",
            "source_url": f"{cli.SWELLMAP_SITE}/surfing/new-zealand/{name}",
            "forecast": [
                {
                    "date": today.isoformat(),
                    "time_local": "07:00",
                    "hour_nz": 7,
                    "rating": 7.0,
                    "wave_m": 1.2,
                    "swell_period_s": 11.0,
                }
            ],
        }

    empty_payloads: list[dict] = []
    with mock.patch.object(cli, "nz_today", return_value=today):
        with mock.patch.object(cli, "surf_payload", side_effect=all_empty):
            with mock.patch.object(cli, "emit", side_effect=lambda data, *_: empty_payloads.append(data)):
                cli.cmd_best_break(args)
    require(len(empty_payloads) == 1, f"expected emitted no-forecast payload, got: {empty_payloads}")
    require(
        empty_payloads[0].get("status") == "no_forecast_for_date"
        and empty_payloads[0].get("fetched_count") == 5
        and empty_payloads[0].get("failed_count") == 0
        and len(empty_payloads[0].get("no_forecast_breaks") or []) == 5,
        f"unexpected no_forecast_for_date payload: {empty_payloads[0]!r}",
    )

    # 5. Documented 'manu bay' alias maps to Raglan.
    require(cli.TIDE_ALIASES.get("manu bay") == "Raglan", "documented 'manu bay' alias missing from TIDE_ALIASES")


def main() -> int:
    result = audit_skill(SKILL_DIR)
    try:
        run_parser_tests()
    except (AssertionError, Exception) as exc:
        result["ok"] = False
        result["errors"].append(f"parser contract failed: {type(exc).__name__}: {exc}")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
