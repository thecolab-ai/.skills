#!/usr/bin/env python3
"""Check both city tables against an ABS sample and the live release."""
from datetime import date
from pathlib import Path

import cli


def check_fixtures():
    page = (Path(__file__).resolve().parents[1] / "tests/fixtures/cpi.html").read_text(encoding="utf-8")
    rows, meta = cli.parse_page(page, date(2026, 12, 23))
    assert meta["released"] == "2026-11-25" and meta["next_release"] == "2027-01-06"
    assert not meta["release_due"] and len(rows) == 9
    assert rows[-1]["all_groups_index"] == "104.91" and rows[0]["annual_change_pct_by_group"]["Housing"] == "8.0"
    assert rows[7]["annual_change_pct_by_group"]["Clothing & footwear"] == "-0.5"
    return page


def main():
    check_fixtures()
    print("[PASS] fixture all groups and annual changes by group")
    result = cli.lookup([])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert [r["area"] for r in result["results"]] == cli.AREAS
    assert result["meta"]["total"] == 9 and result["meta"]["complete_page"]
    print("[PASS] live ABS capital city CPI", result["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
