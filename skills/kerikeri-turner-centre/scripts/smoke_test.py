#!/usr/bin/env python3
"""Check the event cards and live programme."""
from pathlib import Path

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/events.html").read_text(encoding="utf-8")


def fixture():
    (a, b), meta = cli.parse(PAGE, cli.date(2027, 1, 22))
    assert meta["total"] == 2 and not meta["partial"] and meta["latest_data"] == "2027-01-22"
    assert a["date_passed"] and not b["date_passed"] and b["date"] == "2027-01-22"
    assert a["admission"] == "Adult $24, Child $9 (+ booking fee)" and a["end"] is None
    assert b["start"] == "6:00 pm" and b["end"] == "8:30 pm" and b["admission"] == "Free Entry"
    assert b["venue"] == "Test Park Example Street" and b["title"] == "Sample & Show"
if __name__ == "__main__":
    fixture()
    print("[PASS] fixture")
    data = cli.lookup([])
    if "error" in data:
        if data["error"]["code"] not in (4, 5):
            raise SystemExit(data["error"]["message"])
        print("[SKIP]", data["error"]["message"])
    else:
        meta = data["meta"]
        assert meta["returned"] + meta["skipped_count"] == meta["total"] and meta["paging_complete"]
        print("[PASS] live events", meta["latest_data"], meta["returned"], "verified", meta["skipped_count"], "skipped")
