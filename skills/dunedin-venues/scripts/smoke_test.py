#!/usr/bin/env python3
"""Exercise the split calendar payload and a single live request."""
from datetime import date
from pathlib import Path

import cli

SAMPLE = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "calendar.html"


def check_fixture():
    rows = cli.parse_calendar(SAMPLE.read_text(), date(2027, 1, 22))
    assert len(rows) == 2 and rows[0]["date_passed"] and not rows[1]["date_passed"]
    assert rows[0]["event_status"] == "postponed"
    assert rows[0]["start"] is None and rows[1]["start"] == "7.05pm"
    assert rows[0]["event_url"] == "https://dunedinvenues.co.nz/events/sample"


def main():
    check_fixture()
    print("[PASS] fixture: two dates, status and missing start time")
    try:
        board = cli.run(["events"])
    except cli.nzfetch.FetchError as exc:
        print(f"[SKIP] network error: {exc}")
        return
    meta, rows = board["meta"], board["results"]
    assert meta["complete"] and meta["matched_sessions"] == meta["total_sessions"] == len(rows) > 0
    assert any(not row["date_passed"] for row in rows)
    assert all(row["venue"] in meta["venues"] and row["event_url"].startswith(cli.URL + "/") for row in rows)
    print(f"[PASS] live: {len(rows)} dates, {meta['total_events']} events, {len(meta['venues'])} venues")


if __name__ == "__main__":
    main()
