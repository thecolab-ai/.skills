#!/usr/bin/env python3
"""Check board fields and live pagination."""
import json
import subprocess
import sys
from pathlib import Path

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/page.html").read_text()


def fixtures():
    row = cli.card(SAMPLE)
    assert row["locations"] == ["South", "North"]
    assert row["title"] == "Example & Support" and row["agency"] == "Department of Justice"
    assert row["closes_at"] == "2027-01-03T23:55:00+11:00"


def main():
    fixtures()
    print("[PASS] fixture listing and closing time")
    proc = subprocess.run([sys.executable, "scripts/cli.py", "--json"], capture_output=True,
                          cwd=Path(__file__).resolve().parents[1], text=True)
    data = json.loads(proc.stdout)
    if proc.returncode in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    if proc.returncode:
        print("[FAIL]", data["error"]["message"])
        return 1
    meta = data["meta"]
    assert meta["complete"] and len(data["results"]) == meta["total"] > 0
    print("[PASS] live", meta["total"], "listings across", meta["pages"], "pages")
    return 0


if __name__ == "__main__":
    sys.exit(main())
