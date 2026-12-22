#!/usr/bin/env python3
"""Bounded live check. A blocked or unavailable source is a skip, not a pass."""
import json
import subprocess
import sys
from pathlib import Path

CLI = Path(__file__).with_name("cli.py")
CHECKS = (
    (("search", "Almaz-Antey"), lambda p: p["meta"]["result"] == "match"),
    (("goods", "8471.30"), lambda p: p["results"] and p["meta"]["complete"]),
)


def main() -> int:
    failed = False
    for argv, check in CHECKS:
        run = subprocess.run([sys.executable, str(CLI), *argv, "--json"], capture_output=True, text=True, timeout=240, check=False)
        payload = json.loads(run.stdout)
        if run.returncode in (4, 5):
            print(f"[SKIP] live {argv[0]}: {payload['error']['message'][:120]}")
        elif run.returncode == 0 and check(payload):
            print(f"[PASS] live {argv[0]}")
        else:
            failed = True
            print(f"[FAIL] live {argv[0]}: {run.stdout[:300]}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
