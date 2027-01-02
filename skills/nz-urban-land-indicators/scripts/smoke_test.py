#!/usr/bin/env python3
"""Bounded live check of the source."""
import json
import subprocess
import sys
from pathlib import Path

CLI = Path(__file__).with_name("cli.py")
# (arguments, check on the results)
PROBES = (
    (["new-builds", "--area", "New Zealand", "--type", "houses"], lambda rows: rows and 1000 < rows[0]["sale_price_per_m2"] < 50000),
    (["rural-urban", "--all"], lambda rows: len(rows) >= 20 and all(row["rural_urban_ratio"] for row in rows)),
)


def main() -> int:
    failed = False
    for argv, check in PROBES:
        done = subprocess.run([sys.executable, str(CLI), *argv, "--json"], capture_output=True, text=True, timeout=240, check=False)
        label = " ".join(argv)
        try:
            payload = json.loads(done.stdout)
        except ValueError:
            print(f"[FAIL] live {label}: no JSON: {done.stdout[:300]} {done.stderr[:300]}")
            failed = True
            continue
        if done.returncode in {4, 5}:
            print(f"[SKIP] live {label}: {payload['error']['type']}: {payload['error']['message']}")
        elif done.returncode or not check(payload["results"]):
            print(f"[FAIL] live {label}: {done.stdout[:600]}")
            failed = True
        else:
            print(f"[PASS] live {label}: {len(payload['results'])} result(s), data to {payload['meta'].get('latest_data')}")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
