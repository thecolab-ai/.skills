#!/usr/bin/env python3
"""Verify course dates and a live public schedule."""
from datetime import date
from pathlib import Path

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/schedule.html").read_text()


def fixture():
    doc = cli.parse(PAGE, "TEST 101G", 2027, date(2026, 12, 23), {})
    assert doc["meta"]["title"] == "Example & Practice"
    assert doc["meta"]["latest_data"] == "2026-10-12" and doc["meta"]["points"] == 15
    a, b = doc["results"]
    assert a["term"] == "Semester One" and a["start_date"] == "2027-03-11"
    assert b["campus"] == "Another" and b["start_date"] == "2027-04-12"


def main():
    fixture()
    print("[PASS] fixture")
    doc = cli.run(["LAW121G", "--year", "2027"])
    if "error" in doc:
        skip = doc["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", doc["error"]["message"])
        return 0 if skip else 1
    assert doc["meta"]["code"] == "LAW 121G" and doc["results"]
    assert all(r["year"] == 2027 for r in doc["results"])
    print("[PASS] LAW 121G", doc["meta"]["returned"], "of", doc["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
