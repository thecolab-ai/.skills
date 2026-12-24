#!/usr/bin/env python3
"""Check parallel stop lines and the public schedule."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
import cli

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "tests" / "fixtures"
PAGE = (SAMPLES / "schedule.html").read_text()
NOTICE = (SAMPLES / "notice.html").read_text()
NOW = datetime.fromisoformat("2025-01-03T00:01:00+13:00")


def fixtures():
    rows = cli.stops(PAGE)
    assert len(rows) == 7 and rows[3]["start"] == "8.35am"
    assert rows[2]["location"] == "School (term only)" and rows[3]["location"] == "Test shops"
    with patch.object(cli.nzfetch, "fetch_text", return_value=NOTICE):
        holiday = cli.notice(PAGE, NOW)
    assert holiday["break_in_effect"] and holiday["regular_service_resumes"] == "2025-01-07"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture paired visits and holiday dates")
    data = cli.run(["--suburb", "Abbotsford"])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP] upstream unavailable")
            raise SystemExit(0)
        raise SystemExit("[FAIL] timetable or notice changed")
    assert all(r["suburb"] == "ABBOTSFORD" for r in data["results"])
    assert data["meta"]["latest_data"] and "service_break" in data["meta"]
    print("[PASS] live stop and service notice check")
