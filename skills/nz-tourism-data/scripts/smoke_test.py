#!/usr/bin/env python3
"""Bounded live check. A blocked or unavailable source is a skip, not a pass."""
import json
import subprocess
import sys
from pathlib import Path

CLI = Path(__file__).with_name("cli.py")


def main() -> int:
    argv = ["accommodation", "Queenstown", "--property", "hotels", "--from", "2025-10", "--to", "2025-10", "--json"]
    run = subprocess.run([sys.executable, str(CLI), *argv], capture_output=True, text=True, timeout=240, check=False)
    payload = json.loads(run.stdout)
    if run.returncode in (4, 5):
        print(f"[SKIP] live accommodation: {payload['error']['message'][:120]}")
        return 0
    if run.returncode == 0 and 0 < payload["results"][0]["occupancy_rate_percent"] <= 100:
        print("[PASS] live accommodation")
        return 0
    print(f"[FAIL] live accommodation: {run.stdout[:300]}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
