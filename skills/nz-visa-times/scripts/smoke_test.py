#!/usr/bin/env python3
"""Fixture tests plus bounded live probes for nz-visa-times."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import test_offline

CLI = Path(__file__).with_name("cli.py")
PROBES = (
    (["times", "visitor visa"], lambda r: len(r) == 1 and r[0]["last_4_weeks"]["p50"] > 0),
    (["waits", "visitor", "--match", "nzeta"], lambda r: len(r) == 1),
)


def main() -> int:
    print(f"[PASS] fixture {test_offline.run()} offline tests")
    failed = False
    for args, check in PROBES:
        done = subprocess.run([sys.executable, str(CLI), *args, "--json"], text=True, capture_output=True, timeout=90, check=False)
        label = " ".join(args)
        try:
            body = json.loads(done.stdout)
        except json.JSONDecodeError:
            print(f"[FAIL] live {label}: no JSON")
            failed = True
            continue
        if done.returncode in (4, 5):
            print(f"[SKIP] live {label}: {body['error']['message']}")
        elif done.returncode or not body["results"] or not check(body["results"]):
            print(f"[FAIL] live {label}: exit {done.returncode} {json.dumps(body, ensure_ascii=False)[:300]}")
            failed = True
        else:
            print(f"[PASS] live {label}")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
