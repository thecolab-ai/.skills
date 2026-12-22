#!/usr/bin/env python3
"""Offline parser checks plus a few bounded live probes."""
import json
import subprocess
import sys
from pathlib import Path

import checks

CLI = Path(__file__).with_name("cli.py")
PROBES = checks.LIVE_PROBES


def main() -> int:
    checks.run()
    failed = 0
    for arguments, minimum in PROBES:
        name = " ".join(arguments)
        done = subprocess.run([sys.executable, str(CLI), *arguments, "--json"], capture_output=True, text=True, timeout=240)
        data = json.loads(done.stdout)
        if done.returncode in (4, 5) and "404" not in data["error"]["message"]:
            print(f"[SKIP] live {name}: {data['error']['message']}")
        elif done.returncode == 0 and len(data["results"]) >= minimum and data["meta"].get("latest_data"):
            print(f"[PASS] live {name}: {len(data['results'])} rows, data to {data['meta']['latest_data']}")
        else:
            failed += 1
            print(f"[FAIL] live {name}: {done.stdout[:400]}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
