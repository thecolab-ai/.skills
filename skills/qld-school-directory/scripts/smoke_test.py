#!/usr/bin/env python3
"""Check fixtures and run a single bounded live schools lookup."""
import json
import subprocess
import sys
from pathlib import Path

from fixture_checks import check_fixtures


def main():
    check_fixtures()
    try:
        p = subprocess.run([sys.executable, str(Path(__file__).with_name("cli.py")), "search", "--code", "0003", "--sector", "state", "--json"],
                           timeout=45, capture_output=True, text=True)
    except subprocess.TimeoutExpired:
        print("[SKIP] live schools: network error: timeout")
        return 0
    data = json.loads(p.stdout)
    if p.returncode in (4, 5):
        print("[SKIP] live schools:", data["error"]["message"])
        return 0
    if p.returncode:
        print("[FAIL] live schools:", data["error"])
        return 1
    assert data["meta"]["retrieved_at"] and data["results"]
    assert all(r["code"] == "0003" and r["year_levels"] and r["profile"] for r in data["results"])
    print("[PASS] live Allora school:", data["meta"]["matched"], "retrieved", data["meta"]["retrieved_at"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
