#!/usr/bin/env python3
"""Bounded live check: one covered council, one that is not covered."""
import json
import subprocess
import sys
from pathlib import Path

CLI = Path(__file__).with_name("cli.py")


def main() -> int:
    for label, argv, wanted in (
        ("Auckland zone", ["zone", "--lat", "-36.8530", "--lon", "174.7475"], "zone_found"),
        ("Taupō zone", ["zone", "--lat", "-38.6870", "--lon", "176.0702"], "zone_found"),
        ("Hamilton not covered", ["zone", "--lat", "-37.787", "--lon", "175.279"], "not_covered"),
    ):
        done = subprocess.run([sys.executable, str(CLI), *argv, "--json"], capture_output=True, text=True, timeout=120, check=False)
        payload = json.loads(done.stdout)
        if done.returncode in {4, 5}:
            print(f"[SKIP] {label}: {payload['error']['type']}: {payload['error']['message']}")
            continue
        if done.returncode or payload["results"][0]["result"] != wanted:
            print(f"[FAIL] live {label}: {done.stdout[:600]}")
            return 1
        print(f"[PASS] live {label}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
