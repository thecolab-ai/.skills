#!/usr/bin/env python3
"""Check fixtures before reading the NSW monthly table."""
import json
from pathlib import Path
import subprocess
import sys

from test_contract import fixture_checks


def main():
    fixture_checks()
    print("[PASS] fixture NSW regions, dates and failures")
    proc = subprocess.run([sys.executable, str(Path(__file__).with_name("cli.py")), "--json"],
                          capture_output=True, text=True, timeout=40)
    data = json.loads(proc.stdout)
    if proc.returncode in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return
    assert proc.returncode == 0, data.get("error")
    meta = data["meta"]
    assert meta["total"] == len(data["results"]) > 0 and meta["paging_complete"]
    assert all(r["category"] and "current_pct" in r for r in data["results"])
    print(f"[PASS] live {meta['total']} CDI categories")


if __name__ == "__main__":
    main()
