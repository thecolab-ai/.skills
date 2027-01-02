#!/usr/bin/env python3
"""Bounded live check. A blocked or unavailable source is a skip, not a pass."""
import json
import subprocess
import sys
from pathlib import Path

CLI = Path(__file__).with_name("cli.py")
CHECKS = (
    (("national",), lambda rows, meta: len(rows) >= 10 and rows[-1]["filed"] > 50 and rows[-1]["decided"] >= rows[-1]["granted"]),
    (("court", "Wellington", "--year", "2025"), lambda rows, meta: 5 <= rows[0]["filed"] <= 40),
)


def main() -> int:
    failed = False
    for argv, check in CHECKS:
        label = " ".join(argv)
        run = subprocess.run([sys.executable, str(CLI), *argv, "--json"], capture_output=True, text=True, timeout=150, check=False)
        try:
            payload = json.loads(run.stdout)
        except json.JSONDecodeError:
            failed = True
            print(f"[FAIL] live {label}: no JSON: {run.stderr[-300:]}")
            continue
        if run.returncode in (4, 5):
            print(f"[SKIP] live {label}: {payload['error']['message'][:200]}")
        elif run.returncode == 0 and payload["meta"]["retrieved_at"] and check(payload["results"], payload["meta"]):
            print(f"[PASS] live {label}")
        else:
            failed = True
            print(f"[FAIL] live {label}: {run.stdout[:400]}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
