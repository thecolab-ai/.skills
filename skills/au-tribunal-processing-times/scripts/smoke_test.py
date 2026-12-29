#!/usr/bin/env python3
"""Check ART coverage in a trimmed fixture and on the public page."""
from datetime import date
from pathlib import Path

import cli

SAMPLE = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "times.html"


def check_fixture():
    rows, start, end = cli.parse(SAMPLE.read_text(encoding="utf-8") * 2, date(2026, 12, 23))
    assert start == date(2026, 5, 1) and end == date(2026, 10, 31)
    assert len(rows) == 13
    assert rows[0]["p50"] == "10 days"
    assert rows[-1]["key"] == "protection" and rows[-1]["p95"] == "4 years and 6 months"


def main():
    check_fixture()
    print("[PASS] fixture: repeated display copies and mixed units")
    data = cli.run(["times"])
    if error := data.get("error"):
        if error["code"] in (4, 5):
            print("[SKIP] network error:", error["message"])
            return 0
        print("[FAIL]", error)
        return 1
    assert len(data["results"]) == 13 and data["meta"]["latest_data"]
    assert {row["key"] for row in data["results"]} == set(cli.CATEGORIES.values())
    print("[PASS] live: 13 rows through", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
