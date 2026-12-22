#!/usr/bin/env python3
"""Fixture checks plus bounded live probes; an outage is a skip, not a pass."""
from __future__ import annotations

import io
import json
import subprocess
import sys
import unittest
from pathlib import Path

from test_contract import HazardLayers

CLI = Path(__file__).with_name("cli.py")


def live(name: str, hazard: str, lat: str, lon: str, expected: dict[str, str]) -> bool:
    try:
        done = subprocess.run([sys.executable, str(CLI), "at", "--lat", lat, "--lon", lon, "--hazard", hazard, "--json"],
                              capture_output=True, text=True, timeout=28, check=False)
    except subprocess.TimeoutExpired:
        print(f"[SKIP] live {name}: network error: source did not answer in 28 seconds")
        return True
    try:
        payload = json.loads(done.stdout)
        if done.returncode in (4, 5):
            print(f"[SKIP] live {name}: {payload['error']['message']}")
            return True
        assert done.returncode == 0, payload
        gaps = payload["meta"]["could_not_check"]
        assert all("network error" in gap["error"] for gap in gaps), gaps
        seen = {row["layer"]: row["result"] for row in payload["results"]}
        for gap in gaps:
            print(f"[SKIP] live {name}: {gap['layer']}: {gap['error']}")
            expected.pop(gap["layer"], None)
        assert expected.items() <= seen.items(), seen
    except (AssertionError, KeyError, ValueError) as exc:
        print(f"[FAIL] live {name}: {exc}")
        return False
    if expected:
        print(f"[PASS] live {name}")
    return True


def main() -> int:
    outcome = unittest.TextTestRunner(stream=io.StringIO()).run(unittest.defaultTestLoader.loadTestsFromTestCase(HazardLayers))
    if not outcome.wasSuccessful():
        print("[FAIL] fixture hazard layer rules")
        return 1
    print("[PASS] fixture hazard layer rules")
    results = [
        live("Petone tsunami zone", "tsunami", "-41.227", "174.873", {"Tsunami evacuation zones (national)": "mapped here"}),
        live("Kumeū landslide map", "landslide", "-36.776", "174.556", {"Large-scale landslide susceptibility 2025": "mapped here"}),
        live("Mosgiel flood map", "flood", "-45.876", "170.348", {"Known flood hazard areas 2024": "mapped here"}),
    ]
    return 0 if all(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
