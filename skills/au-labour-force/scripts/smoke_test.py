#!/usr/bin/env python3
"""Check labour force estimates and the live ABS release."""
from datetime import date
from pathlib import Path

import cli


def check_fixtures():
    page = (Path(__file__).resolve().parents[1] / "tests/fixtures/labour.html").read_text(encoding="utf-8")
    rows, meta = cli.parse_page(page, "trend", date(2026, 12, 23))
    assert meta["released"] == "2026-12-17" and len(rows) == 9
    assert rows[-2]["code"] == "ACT" and rows[-2]["participation_rate"] == "71.7%"
    rows, meta = cli.parse_page(page, "adjusted", date(2026, 12, 23))
    assert len(rows) == 7 and rows[-2]["unemployment_rate"] == "5.8%"
    assert rows[-1]["code"] == "AU" and rows[-1]["employed_people"] == 14731100
    return page


def main():
    check_fixtures()
    print("[PASS] fixture trend and seasonally adjusted tables")
    result = cli.lookup(["trend"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert [r["code"] for r in result["results"]] == list(cli.STATES)
    assert result["meta"]["total"] == 9 and result["meta"]["complete_page"]
    print("[PASS] live ABS labour force trend", result["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
