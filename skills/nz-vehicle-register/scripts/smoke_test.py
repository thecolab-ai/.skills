#!/usr/bin/env python3
"""Fixture checks plus three bounded live queries. Outages skip; wrong answers fail."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import test_contract

CLI = Path(__file__).resolve().parent / "cli.py"


def main() -> int:
    try:
        test_contract.check_no_individual_records()
        print("[PASS] fixture no command can output an individual vehicle")
        test_contract.check_register()
        test_contract.check_other_tables()
        print("[PASS] fixture register, RUC and licence totals")
    except AssertionError as exc:
        print(f"[FAIL] fixture {exc}")
        return 1
    calls = (
        (["fleet", "--by", "fuel"], lambda rows, meta: meta["total_vehicles"] > 4_000_000 and rows[0]["fuel"] == "PETROL"),
        (["ruc", "--fuel", "electric"], lambda rows, meta: rows[0]["km_purchased"] > 1_000_000),
        (["pass-rates", "--test", "restricted"], lambda rows, meta: 0.3 < rows[0]["pass_rate"] < 0.9),
    )
    for argv, valid in calls:
        try:
            run = subprocess.run([sys.executable, str(CLI), *argv, "--json"], capture_output=True, text=True, timeout=35)
        except subprocess.TimeoutExpired:
            print(f"[SKIP] live {argv[0]} network error: timed out after 35 s")
            continue
        payload = json.loads(run.stdout)
        if run.returncode in (4, 5):
            print(f"[SKIP] live {argv[0]} {payload['error']['message']}")
            continue
        if run.returncode or not valid(payload["results"], payload["meta"]):
            print(f"[FAIL] live {argv[0]} rc={run.returncode} {run.stdout[:300]}")
            return 1
        print(f"[PASS] live {argv[0]} latest={payload['meta']['latest_data']} {payload['results'][0]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
