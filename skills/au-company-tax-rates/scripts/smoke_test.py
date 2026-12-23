#!/usr/bin/env python3
"""Check all three company schedules from a single ATO income year."""
from datetime import date
from pathlib import Path

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"


def check_fixtures():
    index = (FIXTURES / "index.html").read_text(encoding="utf-8")
    page = (FIXTURES / "rates.html").read_text(encoding="utf-8")
    today = date(2026, 12, 23)
    assert cli.schedule_url(index, "2025–26", today).endswith("2025-26")
    assert cli.schedule_url(index, "2022–23", today).endswith("202223")
    rows, _ = cli.parse_page(page, "2025–26", today)
    assert [len(row["bands"]) for row in rows] == [2, 3, 3]
    assert rows[-1]["bands"][1]["income_category"] == "Taxable income: $417–$762"
    return index, page


def main():
    check_fixtures()
    print("[PASS] fixture company bands and notes")
    data = cli.lookup(["2024-25"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert [row["schedule"] for row in data["results"]] == cli.TITLES
    assert data["results"][0]["bands"][0]["rate_percent"] == "25"
    print("[PASS] live 2024-25 three ATO schedules", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
