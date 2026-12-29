#!/usr/bin/env python3
"""Exercise fixture date types and check one live calendar page."""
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


def main():
    check()
    print("[PASS] fixture: individual dates, ranges and recurring events")
    data = cli.lookup([])
    if error := data.get("error"):
        if error["code"] in (4, 5):
            print("[SKIP] network error:", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    rows, meta = data["results"], data["meta"]
    assert rows and len(rows) + meta["skipped_count"] == meta["total"]
    assert all(r["admission_label"] in cli.ADMISSIONS for r in rows)
    print("[PASS] live: calendar admission labels for", len(rows), "events")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
