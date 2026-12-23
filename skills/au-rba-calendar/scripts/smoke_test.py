#!/usr/bin/env python3
"""Check the RBA schedule across a daylight saving transition."""
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import cli


def check_fixtures():
    page = (Path(__file__).resolve().parents[1] / "tests/fixtures/calendar.html").read_text(encoding="utf-8")
    rows = cli.parse_calendar(page, datetime(2027, 1, 1, tzinfo=ZoneInfo(cli.ZONE)))
    assert len(rows) == 8 and rows[0]["end_date"] == "2027-02-09"
    assert rows[3]["scheduled_at"] == "2027-02-23T11:30+11:00"
    assert rows[-1]["scheduled_at"] == "2027-04-06T11:30+10:00"
    return page


if __name__ == "__main__":
    check_fixtures()
    print("[PASS] fixture calendar AEDT and AEST")
    data = cli.lookup(["all"])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        raise SystemExit(0 if skip else 1)
    assert len(data["results"]) == data["meta"]["total"] > 0
    print("[PASS] live", data["meta"]["total"], "scheduled events through", data["meta"]["latest_data"])
