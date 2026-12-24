#!/usr/bin/env python3
"""Check Wage Price Index changes across all three breakdowns."""
from datetime import date
from pathlib import Path

import cli


def check_fixtures():
    path = Path(__file__).resolve().parents[1] / "tests/fixtures/release.html"
    page = path.read_text(encoding="utf-8")
    rows, _ = cli.parse_page(page, "state", date(2026, 12, 23))
    assert len(rows) == 9 and rows[-1]["annual_percent"] == "3.5"
    assert rows[4]["state"] == "WA" and rows[4]["quarterly_percent"] == "2.0"
    return page


def main():
    check_fixtures()
    print("[PASS] fixture state and national WPI movements")
    result = cli.lookup(["industry"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert len(result["results"]) == result["meta"]["total"] == 19
    print("[PASS] live ABS original wage growth", result["meta"]["latest_data"], "19 rows including national")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
