#!/usr/bin/env python3
"""Bounded live check of the current workbook."""
import json
import subprocess
import sys
from pathlib import Path

CLI = Path(__file__).with_name("cli.py")


def main() -> int:
    for argv, field in (
        (["price", "--area", "New Zealand", "--json"], "median_sale_price_nzd"),
        (["index", "--area", "Hamilton City", "--json"], "house_price_index"),
    ):
        done = subprocess.run([sys.executable, str(CLI), *argv], capture_output=True, text=True, timeout=240, check=False)
        payload = json.loads(done.stdout)
        if done.returncode in {4, 5}:
            print(f"[SKIP] {payload['error']['type']}: {payload['error']['message']}")
            continue
        if done.returncode or not payload["results"] or not payload["results"][0][field]:
            print(f"[FAIL] live {argv[0]}: {done.stdout[:600]}")
            return 1
        print(f"[PASS] live {argv[0]} for {payload['results'][0]['area']}, data to {payload['meta']['latest_data']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
