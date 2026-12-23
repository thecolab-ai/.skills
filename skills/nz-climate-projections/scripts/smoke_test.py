#!/usr/bin/env python3
"""Fixture checks, then a few bounded live checks. A blocked or down source is skipped."""
import json
import subprocess
import sys
from pathlib import Path

import test_parsers

LIVE = (
    ("frost change at a Canterbury point", ["point", "--lat", "-43.8", "--lon", "171.8", "--topic", "frost", "--scenario", "middle"],
     lambda r, m: r[0]["baseline_value"] == 41.17 and r[0]["projected_changes"][0]["change"] == -13.43 and m["baseline"] == "1995-2014"),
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
