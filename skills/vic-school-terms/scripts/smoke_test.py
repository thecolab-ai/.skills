#!/usr/bin/env python3
"""Check the real table excerpt before making a single live request."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import cli


def exercise_fixtures():
    html = (Path(__file__).resolve().parents[1] / "tests/fixtures/calendar.html").read_text()
    with patch.object(cli.nzfetch, "fetch_text", return_value=html):
        data = cli.lookup(["2027", "--json"])
        assert data["meta"]["latest_data"] == "2026-10-02T17:03:00+10:00"
        assert data["meta"]["complete"] and data["meta"]["total"] == len(data["results"]) == 4
        assert data["results"][0] == dict(term=1, start="2027-01-27",
                                           student_start="2027-01-28", finish="2027-03-25")
        assert data["results"][3]["finish"] == "2027-12-17"


def main():
    exercise_fixtures()
    print("[PASS] fixture calendar including student start and finish")
    # January 1 is in daylight saving time in Melbourne.
    year = datetime.now(timezone(timedelta(hours=11))).year
    data = cli.lookup([str(year), "--json"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert [r["term"] for r in data["results"]] == [1, 2, 3, 4]
    assert data["results"][0]["student_start"].startswith(f"{year}-")
    print(f"[PASS] live {year} calendar contains four terms")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
