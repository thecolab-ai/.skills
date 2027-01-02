#!/usr/bin/env python3
"""Offline parser tests, then a few small live queries."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

import test_cli

CLI = Path(__file__).with_name("cli.py")
LIVE = (
    ("Kaikōura 2016", ["event", "2016p858000", "--limit", "5"], lambda d: d["results"][0]["pga_horizontal_percent_g"] > 50),
    ("recent quakes", ["recent", "--limit", "3"], lambda d: all("measurements_published" in r for r in d["results"])),
)


def main() -> int:
    outcome = unittest.TextTestRunner(stream=sys.stderr, verbosity=0).run(unittest.defaultTestLoader.loadTestsFromModule(test_cli))
    if not outcome.wasSuccessful() or not outcome.testsRun:
        print("[FAIL] fixture parser tests")
        return 1
    print(f"[PASS] fixture parser tests ({outcome.testsRun})")
    failed = False
    for name, argv, good in LIVE:
        done = subprocess.run([sys.executable, str(CLI), *argv, "--json"], capture_output=True, text=True, timeout=120, check=False)
        payload = json.loads(done.stdout or "{}")
        message = payload.get("error", {}).get("message", done.stderr[-300:])
        if done.returncode in (4, 5):
            print(f"[SKIP] live {name}: exit {done.returncode}: {message}")
        elif done.returncode == 0 and good(payload):
            print(f"[PASS] live {name}: {payload['meta']['count']} results, {payload['meta']['skipped_count']} skipped")
        else:
            print(f"[FAIL] live {name}: exit {done.returncode}: {message or 'unexpected answer'}")
            failed = True
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
