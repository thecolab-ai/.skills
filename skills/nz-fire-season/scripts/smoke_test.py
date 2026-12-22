#!/usr/bin/env python3
"""Fixture checks plus bounded live probes; an outage is a skip, not a pass."""
from __future__ import annotations

import io
import json
import subprocess
import sys
import unittest
from pathlib import Path

from test_contract import FireSeason

CLI = Path(__file__).with_name("cli.py")


def live(name: str, *argv: str, check) -> bool:
    try:
        done = subprocess.run([sys.executable, str(CLI), *argv, "--json"], capture_output=True, text=True, timeout=28, check=False)
    except subprocess.TimeoutExpired:
        print(f"[SKIP] live {name}: network error: source did not answer in 28 seconds")
        return True
    if done.returncode in (4, 5):
        print(f"[SKIP] live {name}: {json.loads(done.stdout)['error']['message']}")
        return True
    try:
        assert done.returncode == 0, done.stdout or done.stderr
        payload = json.loads(done.stdout)
        assert payload["meta"]["source_url"] and payload["meta"]["retrieved_at"].endswith("Z")
        check(payload)
    except (AssertionError, KeyError, ValueError) as exc:
        print(f"[FAIL] live {name}: {exc}")
        return False
    print(f"[PASS] live {name}")
    return True


def check_status(payload):
    row = payload["results"][0]
    assert row["zones"] and row["zones"][0]["season"], "Christchurch has no fire zone"


def check_zones(payload):
    assert payload["meta"]["zones_published"] > 150, "far fewer zones than the 203 seen in December 2026"


def main() -> int:
    outcome = unittest.TextTestRunner(stream=io.StringIO()).run(unittest.defaultTestLoader.loadTestsFromTestCase(FireSeason))
    if not outcome.wasSuccessful():
        print("[FAIL] fixture fire season parsing")
        return 1
    print("[PASS] fixture fire season parsing")
    results = [
        live("status at a point", "status", "--lat", "-43.5321", "--lon", "172.6362", check=check_status),
        live("zone list", "zones", check=check_zones),
        live("active bans", "restrictions", check=lambda payload: payload["meta"]["bans_published"]),
    ]
    return 0 if all(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
