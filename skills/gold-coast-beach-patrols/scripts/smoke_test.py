#!/usr/bin/env python3
"""Check fixtures and run a single bounded live beach patrols lookup."""
import json
import subprocess
import sys
from pathlib import Path

from fixture_checks import check_fixtures


def main():
    check_fixtures()
    try:
        p = subprocess.run([sys.executable, str(Path(__file__).with_name("cli.py")), "patrol", "Surfers Paradise", "--json"],
                           timeout=50, capture_output=True, text=True)
    except subprocess.TimeoutExpired:
        print("[SKIP] live beach patrols: network error: timeout")
        return 0
    data = json.loads(p.stdout)
    if p.returncode in (4, 5):
        print("[SKIP] live beach patrols:", data["error"]["message"])
        return 0
    if p.returncode:
        print("[FAIL] live beach patrols:", data["error"])
        return 1
    assert data["meta"]["retrieved_at"] and data["results"]
    towers = data["results"][0]["towers"]
    assert towers and all(t["tower"] and t["location"] and t["schedule"] for t in towers)
    print("[PASS] live Surfers Paradise towers", len(towers), "reports", data["meta"]["reported"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
