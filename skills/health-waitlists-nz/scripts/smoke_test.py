#!/usr/bin/env python3
"""Offline parser fixtures, then one small live read. An outage or block is a skip."""
import json
import subprocess
import sys
from pathlib import Path

from fixture_checks import CHECKS

CLI = Path(__file__).with_name("cli.py")
LIVE = ["summary"]


def main() -> int:
    for check in CHECKS:
        check()
        print(f"[PASS] fixture {check.__name__}")
    completed = subprocess.run([sys.executable, str(CLI), *LIVE, "--json"], capture_output=True, text=True, timeout=180, check=False)
    payload = json.loads(completed.stdout)
    if completed.returncode in (4, 5):
        print(f"[SKIP] live source unavailable: {payload['error']['message']}")
        return 0
    if completed.returncode:
        print(f"[FAIL] live {payload['error']['message']}")
        return 1
    rows, meta = payload["results"], payload["meta"]
    assert rows and meta["latest_data"] and meta["source_url"].startswith("https://")
    assert len(rows) == 2 and all(row["total_waiting"] > 10000 and row["waiting_under_120_days"] < row["total_waiting"] for row in rows)
    print(f"[PASS] live {' '.join(LIVE)}: latest data {meta['latest_data']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
