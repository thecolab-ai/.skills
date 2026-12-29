#!/usr/bin/env python3
"""Check ACT labels and the live listing."""
import json
import subprocess
import sys
from pathlib import Path

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/board.html").read_text()


def fixtures():
    rows, latest, skipped = cli.parse(SAMPLE, cli.datetime(2026, 12, 23, 12))
    assert latest == "2026-12-01" and len(rows) == 1 and not skipped
    assert rows[0]["heading"] == "Example & Support | Part-time Temporary"
    assert rows[0]["closing_time"] == "2027-01-06 14:59:00"
    assert rows[0]["classification_and_position"] == "Example Level 1 | PNExample"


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
    assert meta["paging_complete"] and len(data["results"]) + meta.get("skipped", 0) == meta["total"]
    assert all(r["organisation"] and r["advertised"] for r in data["results"])
    print("[PASS] live", meta["total"], "adverts, newest", meta.get("latest_data"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
