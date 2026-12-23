#!/usr/bin/env python3
"""Check APRA's hierarchy offline, then read the current page once."""
from datetime import date
from pathlib import Path

import cli


def check_fixtures():
    page = (Path(__file__).resolve().parents[1] / "tests/fixtures/list.html").read_text(encoding="utf-8")
    rows, updated = cli.parse_page(page, date(2026, 12, 23))
    assert updated == date(2026, 12, 21) and len(rows) == 6
    assert rows[0]["adi_entry"] == "B&E Ltd (trading as Bank of us)"
    assert rows[3]["listed_under_entry"] == ["BOQ Specialist (BOQS)", "ME Bank"]
    assert rows[4]["listed_under_entry"] == []
    return page


def main():
    check_fixtures()
    print("[PASS] fixture APRA names and hierarchy")
    result = cli.lookup(["list"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert len(result["results"]) == result["meta"]["listed"] > 40
    print("[PASS] live APRA page", result["meta"]["latest_data"], result["meta"]["listed"], "entries")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
