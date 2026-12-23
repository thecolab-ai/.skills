#!/usr/bin/env python3
"""Bounded live check for nzqa-ncea-stats. An outage is a skip, never a pass."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

CLI = Path(__file__).with_name("cli.py")
CHECKS = (
    ("regional Level 2 rates", ["attainment", "--level", "2", "--region", "all"], lambda d: len({r["group"] for r in d["results"]}) >= 16 and all(0 < r["current_year_rate_percent"] < 100 for r in d["results"])),
    ("Scholarship physics", ["scholarship", "physics"], lambda d: len(d["results"]) >= 10),
)


def main() -> int:
    failed = passed = 0
    for name, argv, check in CHECKS:
        try:
            done = subprocess.run([sys.executable, str(CLI), *argv, "--json"], capture_output=True, text=True, timeout=55)
        except subprocess.TimeoutExpired:
            print(f"[SKIP] live {name}: timed out")
            continue
        data = json.loads(done.stdout)
        if done.returncode in (4, 5):
            print(f"[SKIP] live {name}: network error or blocked source")
        elif done.returncode == 0 and check(data):
            passed += 1
            print(f"[PASS] live {name}")
        else:
            failed += 1
            print(f"[FAIL] live {name}: {data.get('error')}")
    if passed and not failed:
        print("[PASS] live smoke assertions completed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
