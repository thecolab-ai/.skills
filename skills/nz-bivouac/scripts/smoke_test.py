#!/usr/bin/env python3
"""Check hire table and store directory."""
from datetime import date
from pathlib import Path

import cli

FIX = Path(__file__).resolve().parents[1] / "tests/fixtures"
PAGE = (FIX / "hire.html").read_text(encoding="utf-8")
STORE = (FIX / "store.html").read_text(encoding="utf-8")


def check_fixture():
    row, = cli.hire(PAGE)
    assert row["one_day_nzd"] == "12" and row["deposit_nzd"] == "34"
    store, = cli.stores(STORE, date(2026, 1, 12))
    assert not store["click_and_collect"] and store["weekly"]["Sunday"] == "10:00-14:00"
    assert [v["hours"] for v in store["exceptions"]] == ["Closed", "12:00-18:00"]


def main():
    check_fixture()
    print("[PASS] fixture costs and schedules")
    for action in ("hire", "store"):
        result = cli.lookup([action])
        if "error" in result:
            error = result["error"]
            skip = error["code"] in (4, 5)
            print("[SKIP]" if skip else "[FAIL]", action, error["type"], error["message"])
            return 0 if skip else 1
        rows = result["results"]
        info = result["meta"]
        assert rows and info["total"] == len(rows) + info["skipped_count"]
        if info["partial"]:
            print("Partial. Skipped", info["skipped_count"], *info["skipped"])
        print(f"[PASS] live {action} returned {len(rows)} rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
