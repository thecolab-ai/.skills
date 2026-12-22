#!/usr/bin/env python3
"""Bounded live check. A blocked or unavailable source is a skip, not a pass."""
import json
import subprocess
import sys
from pathlib import Path

CLI = Path(__file__).with_name("cli.py")
CHECKS = (
    (("minimum-wage", "--date", "2025-06-01"), lambda r: r["rates"]["Adult"] == 23.50),
    (("earners-levy", "--date", "2025-06-01"), lambda r: r["rate_percent"] == 1.67),
    (("tax-brackets",), lambda r: r["status"] == "published" and len(r["brackets"]) >= 3),
    (("kiwisaver",), lambda r: r["status"] == "published" and r["default_employee_rate_percent"] > 0),
    (("public-holidays", "--date", "2025-12-25"), lambda r: r["name"] == "Christmas Day"),
)


def main() -> int:
    failed = False
    for argv, check in CHECKS:
        run = subprocess.run([sys.executable, str(CLI), *argv, "--json"], capture_output=True, text=True, timeout=120, check=False)
        payload = json.loads(run.stdout)
        if run.returncode in (4, 5):
            print(f"[SKIP] live {argv[0]}: {payload['error']['message'][:120]}")
        elif run.returncode == 0 and check(payload["results"][0]):
            print(f"[PASS] live {argv[0]}")
        else:
            failed = True
            print(f"[FAIL] live {argv[0]}: {run.stdout[:300]}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
