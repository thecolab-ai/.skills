#!/usr/bin/env python3
"""Check the rate history against a fixture and one public page."""
import json
import subprocess
import sys
from pathlib import Path

from test_contract import check_fixture


def main():
    check_fixture()
    print("[PASS] fixture IRD rates, scope and failures")
    proc = subprocess.run([sys.executable, str(Path(__file__).with_name("cli.py")), "--json"],
                          capture_output=True, text=True, timeout=35)
    data = json.loads(proc.stdout)
    if proc.returncode in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    assert proc.returncode == 0, data.get("error")
    rows = data["results"]
    assert data["meta"]["published"] == len(rows) >= 13
    assert rows[0]["effective_from"] > rows[-1]["effective_from"]
    print(f"[PASS] live IRD FBT table has {len(rows)} periods")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
