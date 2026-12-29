#!/usr/bin/env python3
"""Check fixtures and run a single bounded live bookings lookup."""
import json
import subprocess
import sys
from pathlib import Path

from fixture_checks import check_fixtures


def main():
    check_fixtures()
    try:
        p = subprocess.run([sys.executable, str(Path(__file__).with_name("cli.py")), "search", "--limit", "3", "--json"],
                           timeout=40, capture_output=True, text=True)
    except subprocess.TimeoutExpired:
        print("[SKIP] live bookings: network error: timeout")
        return 0
    data = json.loads(p.stdout)
    if p.returncode in (4, 5):
        print("[SKIP] live bookings:", data["error"]["message"])
        return 0
    if p.returncode:
        print("[FAIL] live bookings:", data["error"])
        return 1
    assert data["meta"]["latest_data"] and data["results"]
    assert all(r["vehicle_name"] and r["start"] < r["finish"] and r["booking_date"] >= data["meta"]["from_date"] for r in data["results"])
    print("[PASS] live food truck bookings:", data["meta"]["matched"], "updated", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
