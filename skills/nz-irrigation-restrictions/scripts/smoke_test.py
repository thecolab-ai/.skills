#!/usr/bin/env python3
"""Offline source tests, then a small live probe.

The Canterbury restriction feed is deliberately not probed: its host's
robots.txt disallows automated access, so it is only read for a user's request.
"""
import json
import subprocess
import sys
import unittest
from pathlib import Path

import test_adapters

CLI = Path(__file__).with_name("cli.py")
LIVE = (
    ("Canterbury site list", ["near", "--council", "canterbury", "--lat", "-43.75", "--lon", "171.75", "--limit", "2"]),
    ("Wellington cut-offs and flow", ["status", "--council", "wellington", "--site", "Waiohine River at Gorge"]),
    ("Hawke's Bay site list", ["sites", "--council", "hawkes-bay", "--limit", "2"]),
)


def main() -> int:
    outcome = unittest.TextTestRunner(stream=sys.stderr, verbosity=0).run(unittest.defaultTestLoader.loadTestsFromModule(test_adapters))
    if not outcome.wasSuccessful() or not outcome.testsRun:
        print("[FAIL] fixture source tests")
        return 1
    print(f"[PASS] fixture source tests ({outcome.testsRun})")
    failed = False
    for name, argv in LIVE:
        done = subprocess.run([sys.executable, str(CLI), *argv, "--json"], capture_output=True, text=True, timeout=120, check=False)
        payload = json.loads(done.stdout or "{}")
        if done.returncode in (4, 5):
            print(f"[SKIP] live {name}: {payload['error']['message']}")
        elif done.returncode == 0 and payload.get("results") and payload["meta"].get("retrieved_at"):
            print(f"[PASS] live {name}")
        else:
            print(f"[FAIL] live {name}: exit {done.returncode} {done.stderr.strip()[:200]}")
            failed = True
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
