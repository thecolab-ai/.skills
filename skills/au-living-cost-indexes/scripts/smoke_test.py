#!/usr/bin/env python3
"""Check ABS living cost changes."""
from datetime import date
from pathlib import Path

import cli


def check_fixtures():
    path = Path(__file__).resolve().parents[1] / "tests/fixtures/indexes.html"
    page = path.read_text(encoding="utf-8")
    quarters, annual, meta = cli.parse_page(page, date(2026, 12, 23))
    assert quarters[meta["latest_data"]][0] == "1.2"
    assert annual["2026-06"][-1] == "3.8"
    return page


def main():
    check_fixtures()
    print("[PASS] fixture quarterly and annual movements")
    result = cli.lookup([])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert len(result["results"]) == result["meta"]["total"] == 5
    print("[PASS] live ABS living costs", result["meta"]["latest_data"], "5 groups")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
