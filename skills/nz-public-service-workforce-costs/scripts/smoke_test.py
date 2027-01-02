#!/usr/bin/env python3
"""Bounded live check. A blocked or unavailable source is a skip, not a pass."""
import json
import subprocess
import sys
from pathlib import Path

CLI = Path(__file__).with_name("cli.py")
CHECKS = (
    (("redundancies", "MSD"), lambda rows, meta: len(rows) >= 25 and rows[-1]["june_year"] >= 2026 and any(r["redundancies"] == 86 for r in rows)),
    (("crown",), lambda rows, meta: len(rows) >= 5 and rows[-1]["total_crown_nzd_million"] > 30000),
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
