#!/usr/bin/env python3
"""Fixture checks plus one bounded live probe; an outage is a skip, not a pass."""
from __future__ import annotations

import io
import json
import subprocess
import sys
import unittest
from pathlib import Path

CLI = Path(__file__).with_name("cli.py")


def main() -> int:
    from test_contract import FireHotspots

    outcome = unittest.TextTestRunner(stream=io.StringIO()).run(unittest.defaultTestLoader.loadTestsFromTestCase(FireHotspots))
    if not outcome.wasSuccessful():
        print("[FAIL] fixture FIRMS parsing")
        return 1
    print("[PASS] fixture FIRMS parsing")
    return probe_live()


def probe_live() -> int:
    try:
        done = subprocess.run([sys.executable, str(CLI), "detections", "--limit", "3", "--json"], capture_output=True, text=True, timeout=80, check=False)
    except subprocess.TimeoutExpired:
        print("[SKIP] live FIRMS files: network error: source did not answer in 80 seconds")
        return 0
    try:
        payload = json.loads(done.stdout)
        for failure in payload["meta"].get("satellites_not_checked", []):
            if failure["code"] == 6:
                print(f"[FAIL] live FIRMS files: schema_failure on {failure['satellite']}: {failure['error']}")
                return 1
        if done.returncode in (4, 5):
            print(f"[SKIP] live FIRMS files: {payload['error']['message']}")
            return 0
        assert done.returncode == 0, payload
        assert payload["meta"]["satellites_checked"][0]["rows_in_file"] > 0
        assert len(payload["results"]) == min(3, payload["meta"]["detections_total"])
    except (AssertionError, KeyError, ValueError) as exc:
        print(f"[FAIL] live FIRMS files: {exc}")
        return 1
    print("[PASS] live FIRMS files")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
