#!/usr/bin/env python3
"""Check a trimmed directory and hours table before a live lookup."""
from pathlib import Path

import cli


def fixture():
    root = Path(__file__).resolve().parents[1] / "tests/fixtures"
    directory = (root / "directory.html").read_text(encoding="utf-8")
    page = (root / "hours.html").read_text(encoding="utf-8")
    (row,), skipped = cli.directory(directory)
    assert not skipped
    schedule = cli.schedules(page, row["name"])
    assert row["slug"] == "sample-2" and row["longitude"] == 174.1
    assert "January" in schedule["weekly"][0]["entries"][5]["hours"]
    assert schedule["holidays"][0]["entries"][1] == dict(day="Boxing Day", hours="9am – 3pm")
    return directory, page


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture station and holiday alignment")
    result = cli.lookup(["hours", "hakaru"])
    if "error" in result:
        error = result["error"]
        if error["code"] not in (4, 5):
            print("[FAIL]", error["message"])
            raise SystemExit(1)
        print("[SKIP]", error["message"])
    else:
        row, = result["results"]
        assert row["slug"] == "hakaru" and len(row["weekly"][0]["entries"]) == 7
        assert row["holidays"]
        print("[PASS] live directory and Hakaru hours", result["meta"]["directory_total"], "stations")
