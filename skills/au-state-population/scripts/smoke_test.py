#!/usr/bin/env python3
"""Check annual estimates and the live ABS release."""
from datetime import date
from pathlib import Path

import cli


def check_fixtures():
    page = (Path(__file__).resolve().parents[1] / "tests/fixtures/annual.html").read_text(encoding="utf-8")
    rows, meta = cli.parse_page(page, date(2026, 12, 23))
    assert meta["released"] == "2026-12-17" and len(rows) == 8
    assert rows[0]["population_thousands"] == "8681.3"
    assert rows[0]["net_interstate_migration"] == -19488
    assert rows[-1]["code"] == "ACT" and rows[-1]["births"] == 5183
    return page


def main():
    check_fixtures()
    print("[PASS] fixture state population and migration tables")
    result = cli.lookup(["annual"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert [r["code"] for r in result["results"]] == list(cli.STATES)
    assert result["meta"]["total"] == 8 and result["meta"]["complete_page"]
    print("[PASS] live ABS annual estimates and components", result["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
