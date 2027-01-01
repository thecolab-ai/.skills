#!/usr/bin/env python3
"""Check a trimmed page and the current NZ releases."""
from datetime import date
from pathlib import Path

import cli

PAGE = (Path(__file__).resolve().parents[1] / "tests/fixtures/new.html").read_text(encoding="utf-8")


def check_fixture():
    count, rows = cli.page_rows(PAGE, "new", 1, date(2026, 12, 24))
    assert count == len(rows) == 1
    assert rows[0]["title"] == "Demo & More (LP)" and rows[0]["format"] == "LP"
    assert rows[0]["price_nzd"] == "45.00" and rows[0]["release_date"] == "2026-12-04"
    assert rows[0]["availability"] == "ETA: 2-5 business days"


def main():
    check_fixture()
    print("[PASS] fixture edition, release date and supplier ETA")
    result = cli.lookup(["new"])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["type"], error["message"])
        return 0 if skip else 1
    rows = result["results"]
    assert rows and result["meta"]["total"] == len(rows)
    print(f"[PASS] live NZ releases {len(rows)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
