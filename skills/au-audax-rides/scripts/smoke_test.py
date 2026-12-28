#!/usr/bin/env python3
"""Check a trimmed register, then read the current month."""
from datetime import date
from pathlib import Path

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/register.html").read_text(encoding="utf-8")
TODAY = date(2026, 12, 24)


def fixture():
    stamp, rows, skipped = cli.parse(PAGE, TODAY)
    assert stamp == "2026-12-23" and not skipped and len(rows) == 2
    assert rows[0]["event_status"] == "Open" and rows[0]["date"] == "2027-01-04"
    assert rows[1]["name"] == "Example & Test" and rows[1]["time"] == "06:30"
    assert rows[1]["event_status"] == "Scheduled Cancelled"


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture register with cancellation")
    data = cli.lookup([])
    assert data["results"] and not data["meta"]["partial"], data.get("error", data["meta"])
    print("[PASS] live register", data["meta"]["window_start"], len(data["results"]))
