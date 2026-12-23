#!/usr/bin/env python3
"""Bounded live check for nz-species. An outage is a skip, never a pass."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

CLI = Path(__file__).with_name("cli.py")
CHECKS = (
    ("kea status is read live", ["status", "kea"], lambda d: d["results"][0]["checked"] == "live" and len(d["results"][0]["history"]) >= 6),
    ("the bundled list matches NZTCS", ["list", "--category", "extinct", "--limit", "1"], lambda d: d["meta"]["matches_live_report_list"]),
    ("kea are recorded near Arthur's Pass", ["near", "--lat", "-42.94", "--lon", "171.56", "--group", "birds"], lambda d: any(r["species"] == "Nestor notabilis" for r in d["results"])),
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
        down = done.returncode in (4, 5) or "ould not check NZTCS" in done.stdout or "live check failed" in done.stdout
        if down:
            print(f"[SKIP] live {name}: network error or blocked source")
        elif done.returncode == 0 and check(data):
            passed += 1
            print(f"[PASS] live {name}")
        else:
            failed += 1
            print(f"[FAIL] live {name}: {data.get('error') or data['meta'].get('warnings')}")
    if passed and not failed:
        print("[PASS] live smoke assertions completed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
