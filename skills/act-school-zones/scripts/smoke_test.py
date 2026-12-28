#!/usr/bin/env python3
"""Check historical and live PEA information."""
from datetime import date
from pathlib import Path

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/suburbs.html").read_text()


def fixtures():
    row = cli.parse(SAMPLE, "Whitlam", date(2026, 12, 23))["results"][0]
    assert "Evelyn Scott School" in row["school_details"]
    assert "years 3 to 6" in row["changes_mentioning_suburb"][0]["text"]
    assert "surrounding rural area" in cli.parse(SAMPLE, "Hall", date(2026, 12, 23))["results"][0]["area_notes"][0]


def main():
    fixtures()
    print("[PASS] fixture geographic and year-level exceptions")
    data = cli.lookup(["Florey", "--json"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    row = data["results"][0]
    assert row["suburb"] == "Florey" and "College" in row["school_details"]
    print("[PASS] live", data["meta"]["suburbs_in_table"], "suburbs", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
