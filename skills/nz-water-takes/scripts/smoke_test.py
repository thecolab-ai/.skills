#!/usr/bin/env python3
"""Offline tests, then one small live query per council."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

import test_takes

CLI = Path(__file__).with_name("cli.py")
LIVE = (
    ("Waikato takes", ["takes", "--council", "waikato", "--lat", "-37.9", "--lon", "175.6", "--km", "3"]),
    ("Canterbury takes", ["takes", "--council", "canterbury", "--lat", "-43.75", "--lon", "171.75", "--km", "3"]),
    ("Bay of Plenty allocation", ["allocation", "--council", "bay-of-plenty", "--lat", "-37.8", "--lon", "176.35"]),
    ("Northland allocation", ["allocation", "--council", "northland", "--lat", "-35.4", "--lon", "173.9"]),
)


def main() -> int:
    outcome = unittest.TextTestRunner(stream=sys.stderr, verbosity=0).run(unittest.defaultTestLoader.loadTestsFromModule(test_takes))
    if not outcome.wasSuccessful() or not outcome.testsRun:
        print("[FAIL] fixture source tests")
        return 1
    print(f"[PASS] fixture source tests ({outcome.testsRun})")
    failed = False
    for name, argv in LIVE:
        done = subprocess.run([sys.executable, str(CLI), *argv, "--json"], capture_output=True, text=True, timeout=180, check=False)
        payload = json.loads(done.stdout or "{}")
        if done.returncode in (4, 5):
            print(f"[SKIP] live {name}: {payload['error']['message']}")
        elif done.returncode == 0 and payload.get("results") and payload["meta"]["all_pages_read"]:
            print(f"[PASS] live {name}")
        else:
            print(f"[FAIL] live {name}: exit {done.returncode} {json.dumps(payload.get('error'))}")
            failed = True
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
