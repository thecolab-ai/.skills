#!/usr/bin/env python3
"""Check fixtures then read the previous season of trades."""
import json
from pathlib import Path
import subprocess
import sys

from test_contract import fixture_checks


def main():
    fixture_checks()
    print("[PASS] fixture season, zones and failures")
    proc = subprocess.run([sys.executable, str(Path(__file__).with_name("cli.py")), "--season", "previous", "--json"],
                          capture_output=True, text=True, timeout=40)
    data = json.loads(proc.stdout)
    if proc.returncode in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return
    assert proc.returncode == 0, data.get("error")
    meta = data["meta"]
    assert meta["total"] == len(data["results"]) + meta["skipped_count"] > 0 and meta["paging_complete"]
    assert all(r["date"] and r["water_share_aud_per_ml"] for r in data["results"])
    print(f"[PASS] live {meta['total']} permanent trade rows")


if __name__ == "__main__":
    main()
