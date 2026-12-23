#!/usr/bin/env python3
"""Check both public visa tables in a fixture and live."""
from datetime import date
from pathlib import Path

import cli

SAMPLE = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "medians.html"


def check_fixture():
    rows, month = cli.parse(SAMPLE.read_text(encoding="utf-8"), date(2026, 12, 23))
    assert month == "2026-11" and len(rows) == 6
    assert [r["median"] for r in rows] == [
        "9 Months", "22 Months", "57 Days", "14 Days", "Less than 1 Day", "77 Days"]
    assert "300, 309 and 820" in rows[1]["department_comments"]
    assert "600, 601 and 651" in rows[4]["department_comments"]


def main():
    check_fixture()
    print("[PASS] fixture: all category medians and grouped subclasses")
    data = cli.run(["medians"])
    if error := data.get("error"):
        if error["code"] in (4, 5):
            print("[SKIP] network error:", error["message"])
            return 0
        print("[FAIL]", error)
        return 1
    assert len(data["results"]) == 6 and data["meta"]["latest_data"]
    assert {row["program"] for row in data["results"]} == set(cli.PROGRAMS)
    print("[PASS] live: both programmes", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
