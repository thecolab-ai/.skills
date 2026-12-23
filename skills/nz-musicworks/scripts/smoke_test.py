#!/usr/bin/env python3
"""Check the directory structure offline and read one public page."""
from pathlib import Path

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/stores.html").read_text(encoding="utf-8")


def check_fixture():
    row, = cli.parse(SAMPLE, "2099-12-25")
    assert row["address"] == "1 Example Road Tāmaki" and row["weekly_hours"][-1] == "Sunday Closed"
    closed, opened = row["special_hours"]
    assert closed["date"] == "2099-12-25" and closed["open"] is None
    assert opened["close"] == "4:00PM"


def main():
    check_fixture()
    print("[PASS] fixture weekly and dated hours")
    result = cli.lookup([])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["type"], error["message"])
        return 0 if skip else 1
    rows = result["results"]
    assert rows and len(rows) == result["meta"]["total"]
    assert all(len(r["weekly_hours"]) == 7 for r in rows)
    print(f"[PASS] live directory count and hours for {len(rows)} shops")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
