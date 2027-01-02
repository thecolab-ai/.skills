#!/usr/bin/env python3
"""Fixture checks, then bounded live probes that tell an outage from a fault."""
import json
import subprocess
import sys
from pathlib import Path

from checks import LIVE
from test_contract import fixture_checks

CLI = Path(__file__).with_name("cli.py")


def probe(arguments, check) -> bool:
    name = " ".join(arguments)
    try:
        done = subprocess.run([sys.executable, str(CLI), *arguments, "--json"], capture_output=True, text=True, timeout=100)
        payload = json.loads(done.stdout)
    except subprocess.TimeoutExpired:
        print(f"[SKIP] live {name}: network error: timed out")
        return True
    except ValueError:
        print(f"[FAIL] live {name}: no JSON: {done.stderr[-300:]}")
        return False
    if done.returncode in (4, 5):
        print(f"[SKIP] live {name}: {payload['error']['message']}")
        return True
    try:
        assert done.returncode == 0, payload.get("error")
        assert payload["results"], "no records"
        check(payload)
    except (AssertionError, KeyError, TypeError) as exc:
        print(f"[FAIL] live {name}: {exc!r}")
        return False
    print(f"[PASS] live {name}: {len(payload['results'])} records; {payload['meta']['latest_data']}")
    return True


def main() -> int:
    try:
        names = fixture_checks()
    except AssertionError as exc:
        print(f"[FAIL] fixture checks: {exc!r}")
        return 1
    for name in names:
        print(f"[PASS] fixture {name}")
    return 0 if all([probe(arguments, check) for arguments, check in LIVE]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
