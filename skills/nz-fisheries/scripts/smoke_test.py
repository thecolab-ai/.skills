#!/usr/bin/env python3
"""Fixture checks, then a few bounded live checks. A blocked or down source is skipped."""
import json
import subprocess
import sys
from pathlib import Path

import test_parsers

LIVE = (
    ("snapper catch and limits", ["stock", "SNA1", "--year", "2025"], lambda r, m: r[0]["commercial_limit_tacc"] == 4500000 and r[0]["year_complete"]),
    ("the quota area at a point", ["areas", "--lat", "-36.6", "--lon", "175.05", "--species", "SNA"], lambda r, m: r[0]["stock_code"] == "SNA1"),
)


def live(arguments: list) -> tuple:
    done = subprocess.run([sys.executable, str(Path(__file__).with_name("cli.py")), *arguments, "--json"],
                          capture_output=True, text=True, timeout=110, check=False)
    return done.returncode, json.loads(done.stdout)


def main() -> int:
    if not test_parsers.passed():
        print("[FAIL] fixture parser tests")
        return 1
    print("[PASS] fixture parser tests")
    failed = False
    for name, arguments, check in LIVE:
        code, payload = live(arguments)
        if code in (4, 5):
            print(f"[SKIP] live {name}: {payload['error']['message']}")
        elif code == 0 and check(payload["results"], payload["meta"]):
            print(f"[PASS] live {name}")
        else:
            failed = True
            print(f"[FAIL] live {name}: {payload.get('error', 'unexpected result')}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
