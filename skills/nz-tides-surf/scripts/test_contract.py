#!/usr/bin/env python3
"""Deterministic repository and parser contract test for nz-tides-surf."""
from __future__ import annotations

import datetime as dt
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
    require("swellmap timed out" in exc_text, f"best-break dropped error details: {exc_text!r}")

    # 4. Documented 'manu bay' alias maps to Raglan.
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
