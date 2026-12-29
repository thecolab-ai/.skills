#!/usr/bin/env python3
"""Check listing, detail and the live ANU board."""
import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
BOARD = (ROOT / "tests/fixtures/board.html").read_text()
AD = (ROOT / "tests/fixtures/detail.html").read_text()
NOW = cli.datetime(2027, 1, 20, 23, 54, tzinfo=cli.ZoneInfo("Australia/Sydney"))


def fixtures():
    with patch.object(cli, "fetch_page", side_effect=[BOARD, AD]):
        rows, pages = cli.board(NOW.date())
        record = cli.advert(cli.ROOT + "example", NOW)
    assert pages == len(rows) == 1
    assert rows[0]["categories"] == ["Academic", "Professional"]
    assert rows[0]["closing_on"] == "Closing on: Jan 20 2027"
    assert record["locations"] == ["Washington, United States"]
    assert record["closing_at"] == "Closing at: Jan 20 2027 - 23:55 AEDT"
    assert record["closing_time_passed"] is False


def main():
    fixtures()
    print("[PASS] fixture board and advert")
    proc = subprocess.run([sys.executable, "scripts/cli.py", "--json"], cwd=ROOT, capture_output=True, text=True)
    data = json.loads(proc.stdout)
    if proc.returncode in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    if proc.returncode:
        print("[FAIL]", data["error"]["message"])
        return 1
    meta = data["meta"]
    assert meta["paging_complete"] and len(data["results"]) + meta["skipped_count"] == meta["total"]
    if meta["partial"]:
        print("[FAIL] unreadable adverts", meta["skipped"])
        return 1
    assert all(r["slug"] and r["classifications"] for r in data["results"])
    print("[PASS] live", meta["total"], "adverts across", meta["pages"], "pages")
    return 0


if __name__ == "__main__":
    sys.exit(main())
