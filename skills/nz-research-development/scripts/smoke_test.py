#!/usr/bin/env python3
"""Fixture tests, then one bounded live read."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
LIVE = ["figures", "--measure", "spending", "--by", "sector", "--name", "business"]


def check(data: dict) -> None:
    values = [r["value"] for r in data["results"] if r["value"] is not None]
    assert len(values) >= 4 and min(values) > 1_000, data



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
