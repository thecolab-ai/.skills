#!/usr/bin/env python3
"""Fixture tests, then one bounded live read."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
LIVE = ["ratios", "--industry", "H451100", "--size", "small"]


def check(data: dict) -> None:
    assert len(data["results"]) == 8 and all(r["turnover_band_nzd"]["max"] for r in data["results"]), data
    assert any(r["ratio"] == "Gross profit ratio" and 0 < r["median"] < 1 for r in data["results"]), data



def main() -> int:
    offline = subprocess.run([sys.executable, str(HERE / "test_offline.py"), "-q"], capture_output=True, text=True, timeout=60, check=False)
    if offline.returncode:
        print("[FAIL] fixture tests\n" + offline.stderr[-1500:])
        return 1
    print("[PASS] fixture tests: parsing, filters, missing values, source faults")
    live = subprocess.run([sys.executable, str(HERE / "cli.py"), *LIVE, "--json"], capture_output=True, text=True, timeout=110, check=False)
    data = json.loads(live.stdout)
    if live.returncode in (4, 5):
        print(f"[SKIP] live read: network error: {data['error']['message'][:300]}")
        return 0
    if live.returncode:
        print(f"[FAIL] live read: exit {live.returncode}: {data['error']['message'][:300]}")
        return 1
    check(data)
    print(f"[PASS] live read: {len(data['results'])} rows, data to {data['meta']['latest_data']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
