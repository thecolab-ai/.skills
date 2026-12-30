#!/usr/bin/env python3
"""Check split schedules, then read one live timetable."""
from datetime import datetime
from pathlib import Path
import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests" / "fixtures" / "hours.html").read_text()
NOW = datetime.fromisoformat("2025-01-01T00:01:00+13:00")


def fixtures():
    groups, dates, notices = cli.parse(PAGE, NOW)
    assert [r["past"] for r in dates] == [True, True, False, False]
    assert dates[0]["hours"] == "7am–1pm" and dates[2]["end"] == "2025-01-01"
    assert notices[0]["text"] == "Example changes."
    row = groups[2]["schedule"][2]
    assert row["hours"] == "10am to 5pm" and row["waves_and_sprays"] == "2pm to 3pm"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture times and local dates")
    data = cli.run([])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP] upstream unavailable")
            raise SystemExit(0)
        raise SystemExit("[FAIL] opening hours changed")
    assert data["results"][0]["area"] == "Main facility"
    assert data["results"][2]["schedule"][0]["waves_and_sprays"]
    print("[PASS] live facility and waves schedules")
