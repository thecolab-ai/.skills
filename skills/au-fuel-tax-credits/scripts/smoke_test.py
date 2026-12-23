#!/usr/bin/env python3
"""Check ATO business fuel rates and date boundaries."""
from datetime import date
from pathlib import Path

import cli


def check_fixtures():
    fixtures = Path(__file__).resolve().parents[1] / "tests/fixtures"
    pages = {year: (fixtures / f"{year}.html").read_text(encoding="utf-8") for year in (2025, 2026)}
    today = date(2026, 12, 23)
    for day, expected in [("2025-07-01", "18.4"), ("2025-08-04", "19.2"), ("2026-02-02", "20.2"),
                          ("2026-04-01", "20.6"), ("2026-07-01", "20.2"), ("2026-08-03", "21.3")]:
        acquired = date.fromisoformat(day)
        year = acquired.year - int(acquired.month < 7)
        rows, meta, _ = cli.parse_page(pages[year], year, acquired, today)
        assert meta["effective_from"] == day and rows[0]["heavy_public_roads"] == expected
    return pages


def main():
    check_fixtures()
    print("[PASS] fixture six business fuel periods")
    for args in [["2026-04-01"], ["2026-08-03"]]:
        result = cli.lookup(args)
        if "error" in result:
            error = result["error"]
            if error["code"] in (4, 5):
                print("[SKIP]", error["message"])
                return 0
            print("[FAIL]", error["message"])
            return 1
        assert len(result["results"]) == result["meta"]["total"] == 6
        print("[PASS] live", result["meta"]["caption"], result["meta"]["total"], "rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
