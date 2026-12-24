#!/usr/bin/env python3
"""Verify ABS State Accounts against the fixture and the live release."""
from datetime import date
from pathlib import Path

import cli


def check_fixtures():
    path = Path(__file__).resolve().parents[1] / "tests/fixtures/release.html"
    page = path.read_text(encoding="utf-8")
    rows, _ = cli.parse_page(page, date(2026, 12, 23))
    assert len(rows) == 9 and rows[-1]["gsp_volume_percent"] == "2.3"
    assert rows[4]["state"] == "WA" and rows[4]["gsp_per_capita_volume_percent"] == "0.2"
    return page


def main():
    check_fixtures()
    print("[PASS] fixture state and national volume changes")
    result = cli.lookup([])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert len(result["results"]) == result["meta"]["total"] == 9
    print("[PASS] live ABS State Accounts", result["meta"]["latest_data"], "9 rows including national")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
