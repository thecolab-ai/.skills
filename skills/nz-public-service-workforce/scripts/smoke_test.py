#!/usr/bin/env python3
"""Bounded live check. A blocked or unavailable source is a skip, not a pass."""
import json
import subprocess
import sys
from pathlib import Path

CLI = Path(__file__).with_name("cli.py")
CHECKS = (
    (("headcount",), lambda rows: any(r["agency"] == "TOTAL - Public Service" and max(r["fte"].values()) > 30000 for r in rows)),
    (("contractors", "Inland Revenue", "--from", "2025"), lambda rows: rows[0]["period_end"] == "2025-06-30" and rows[0]["opex_nzd"] > 0),
    (("pay", "Customs", "--year", "2025"), lambda rows: rows[0]["average_salary_nzd"] > 50000),
)


def main() -> int:
    failed = False
    for argv, check in CHECKS:
        run = subprocess.run([sys.executable, str(CLI), *argv, "--json"], capture_output=True, text=True, timeout=120, check=False)
        payload = json.loads(run.stdout)
        if run.returncode in (4, 5):
            print(f"[SKIP] live {argv[0]}: {payload['error']['message'][:120]}")
        elif run.returncode == 0 and check(payload["results"]):
            print(f"[PASS] live {argv[0]}")
        else:
            failed = True
            print(f"[FAIL] live {argv[0]}: {run.stdout[:300]}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
