#!/usr/bin/env python3
"""Check listing fixtures before reading live pages."""
import json
from pathlib import Path
import subprocess
import sys

from test_contract import fixture_checks


def main():
    fixture_checks()
    print("[PASS] fixture paging, windows, filtering and failures")
    proc = subprocess.run([sys.executable, str(Path(__file__).with_name("cli.py")), "--json"],
                          capture_output=True, text=True, timeout=40)
    data = json.loads(proc.stdout)
    if proc.returncode in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return
    assert proc.returncode == 0, data.get("error")
    meta = data["meta"]
    assert meta["total"] == len(data["results"]) + meta["skipped_count"] and meta["paging_complete"]
    assert all(r["suburbs"] and r["start"].endswith("+10:00") for r in data["results"])
    print(f"[PASS] live {meta['total']} alerts on {meta['pages']} pages")


if __name__ == "__main__":
    main()
