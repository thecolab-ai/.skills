#!/usr/bin/env python3
"""Bounded live check of the source."""
import json
import subprocess
import sys
from pathlib import Path

CLI = Path(__file__).with_name("cli.py")
# (arguments, check on the results)
PROBES = (
    (["ratio", "--area", "New Zealand"], lambda rows: len(rows) == 1 and 3 < rows[0]["price_to_income_ratio"] < 20),
    (["change", "--area", "Auckland", "--area-type", "council"], lambda rows: len(rows) == 3 and all(row["annual_change_percent"] is not None for row in rows)),
    (["rent-share", "--area", "Hamilton"], lambda rows: rows[0]["percent_spending_40_or_more"] > 5),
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
