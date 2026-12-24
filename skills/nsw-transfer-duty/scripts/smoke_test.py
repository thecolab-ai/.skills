#!/usr/bin/env python3
"""Check staged rates, midyear changes and the live NSW schedules."""
from datetime import date
from pathlib import Path

import cli


def check_fixtures():
    path = Path(__file__).resolve().parents[1] / "tests/fixtures"
    current, past = [(path / name).read_text(encoding="utf-8") for name in ("current.html", "past.html")]
    today = date(2026, 12, 23)
    rows, _ = cli.parse(current, 2026, True, today)
    assert rows[-1]["dutiable_value"] == "$3,870,400"
    archive, _ = cli.parse(past, 2021, False, today)
    assert len(archive) == 14 and archive[7]["effective_from"] == "2022-02-01"
    return current, past


def main():
    check_fixtures()
    print("[PASS] fixture current and midyear schedules")
    for year in ("current", "2023-24"):
        result = cli.lookup([year])
        if "error" in result:
            error = result["error"]
            if error["code"] in (4, 5):
                print("[SKIP]", error["message"])
                continue
            print("[FAIL]", error["message"])
            return 1
        rows = result["results"]
        assert rows[0]["kind"] == "general" and rows[-1]["kind"] == "premium"
        print("[PASS] live Revenue NSW", result["meta"]["financial_year"], len(rows), "rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
