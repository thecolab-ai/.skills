#!/usr/bin/env python3
"""Exercise all calendar date types with the public data structure offline."""
from datetime import datetime
import html
import json
from pathlib import Path
import cli

ROOT = Path(__file__).resolve().parents[1]
ITEMS = json.loads((ROOT / "tests" / "fixtures" / "events.json").read_text(encoding="utf-8"))
NOW = datetime(2026, 12, 24)


def page(items):
    return ('<html><title>What&#039;s on &raquo; The Arts Centre</title>'
            f'<events :events="{html.escape(json.dumps(items))}" :count="3"></events></html>')


def check():
    rows, skipped = cli.directory(page(ITEMS), NOW.date())
    assert len(rows) == 3 and not skipped
    market, series, recurring = rows
    assert len(market["dates"]) == 7 and "2027-01-23" in market["dates"]
    assert market["venue"] == "Market Square" and market["admission_label"] == "Free"
    assert not series["dates"] and series["start"] == "2027-02-22"
    assert series["admission_label"] == "No price"
    assert recurring["recurrence"] == ["Saturday"] and recurring["date_state"] == "unknown"


if __name__ == "__main__":
    check()
    print("PASS individual dates, ranges and recurring events")
