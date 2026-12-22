#!/usr/bin/env python3
"""Fixture checks plus one bounded live read of the three councils."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import test_contract

CLI = Path(__file__).resolve().parent / "cli.py"


def main() -> int:
    try:
        test_contract.check_empty_answers()
        print("[PASS] fixture empty answers name the councils checked and never say a road is open")
        test_contract.check_rows()
        print("[PASS] fixture council rows")
    except AssertionError as exc:
        print(f"[FAIL] fixture {exc}")
        return 1
    try:
        run = subprocess.run([sys.executable, str(CLI), "closures", "--json"], capture_output=True, text=True, timeout=80)
    except subprocess.TimeoutExpired:
        print("[SKIP] live network error: timed out")
        return 0
    payload = json.loads(run.stdout)
    if run.returncode in (4, 5):
        print(f"[SKIP] live {payload['error']['message']}")
        return 0
    if run.returncode:
        print(f"[FAIL] live rc={run.returncode} {run.stdout[:300]}")
        return 1
    failed = False
    for entry in payload["meta"]["coverage"]:
        if entry["checked"]:
            print(f"[PASS] live {entry['council']} entries={entry['entries']} synced={entry['latest_data']}")
        elif "network error" in entry["problem"]:
            print(f"[SKIP] live {entry['council']} {entry['problem']}")
        else:
            print(f"[FAIL] live {entry['council']} {entry['problem']}")
            failed = True
    if any(row["category"] == "unknown" for row in payload["results"]):
        print("[FAIL] live a council uses a status this tool does not know")
        failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
