#!/usr/bin/env python3
"""Fixture plus one live, bounded schedule request."""
import json
import subprocess
import sys
from pathlib import Path

from test_contract import check_listing


def main():
    check_listing()
    print("[PASS] fixture schedule, street list, date and exclusion checks")
    run = subprocess.run([sys.executable, str(Path(__file__).with_name("cli.py")), "works", "--json"],
                         timeout=40, capture_output=True, text=True)
    data = json.loads(run.stdout)
    if run.returncode:
        marker = "SKIP" if run.returncode in (4, 5) else "FAIL"
        print(f"[{marker}] {data['error']['message']}")
        return int(marker == "FAIL")
    rows = data["results"]
    assert rows and len(rows) == data["meta"]["matched"] == data["meta"]["total_planned"]
    assert all(r["region"] and r["suburbs"] and r["starts_at"].endswith("+09:30")
               and r["scheduled_end"] > r["starts_at"] for r in rows)
    print(f"[PASS] live schedule contains {len(rows)} dated notices")
    return 0


if __name__ == "__main__":
    sys.exit(main())
