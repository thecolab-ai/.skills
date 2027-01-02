#!/usr/bin/env python3
"""Bounded live checks. A blocked or unavailable source is a skip, not a pass."""
import json
import subprocess
import sys
from pathlib import Path

CLI = Path(__file__).with_name("cli.py")
CHECKS = [
    (("wells", "--name", "Mangahewa-30"), lambda rows: rows[0]["total_depth_m"] == 4456),
    (("wells", "--permit", "38150", "--limit", "5"), lambda rows: len(rows) == 5),
    (("reports", "--region", "Taranaki", "--limit", "5"), lambda rows: len(rows) == 5 and rows[0]["ended"] > "2026"),
]


def main() -> int:
    failed = False
    for argv, good in CHECKS:
        name = "live " + " ".join(argv)
        run = subprocess.run([sys.executable, str(CLI), *argv, "--json"], capture_output=True, text=True, timeout=150, check=False)
        try:
            payload = json.loads(run.stdout)
        except json.JSONDecodeError:
            payload = {"results": [], "error": {"message": (run.stderr or run.stdout)[-300:]}}
        if run.returncode in (4, 5):
            print(f"[SKIP] {name}: {payload['error']['message'][:200]}")
        elif run.returncode == 0 and payload["results"] and good(payload["results"]):
            print(f"[PASS] {name}")
        else:
            failed = True
            print(f"[FAIL] {name}: exit {run.returncode}: {json.dumps(payload.get('error') or payload['results'][:1])[:300]}")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
