#!/usr/bin/env python3
"""Check both trimmed schedules and each live ATO rate page."""
from pathlib import Path

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"


def check_fixtures():
    pages = {}
    for kind, suffix in cli.PAGES.items():
        page = (FIXTURES / (suffix + ".html")).read_text(encoding="utf-8")
        rows, notes = cli.parse_page(page, kind, "2026-12-31", cli.date(2026, 12, 23))
        assert notes["total"] == 7 and notes["returned"] == 1
        assert rows[0]["annual_percent"] == {"gic": "11.51", "sic": "7.51"}[kind]
        pages[kind] = page
    return pages


def main():
    check_fixtures()
    print("[PASS] fixture GIC and SIC schedules")
    for kind in cli.PAGES:
        data = cli.lookup([kind, "2026-07-01"])
        if "error" in data:
            error = data["error"]
            if error["code"] in (4, 5):
                print("[SKIP]", error["message"])
                return 0
            print("[FAIL]", error["message"])
            return 1
        row, = data["results"]
        assert row["start"] == "2026-07-01" and row["end"] == "2026-09-30"
        assert row["charge"] == kind.upper() and data["meta"]["total"] > 80
        print("[PASS] live", kind, data["meta"]["total"], "quarters")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
