#!/usr/bin/env python3
"""Check the monthly spending cross-tab and live ABS tables."""
from datetime import date
from pathlib import Path

import cli


def check_fixtures():
    page = (Path(__file__).resolve().parents[1] / "tests/fixtures/release.html").read_text(encoding="utf-8")
    rows, meta = cli.parse_page(page, date(2026, 12, 23))
    assert meta["released"] == "2026-11-30" and meta["next_release"] == "2027-01-12"
    assert not meta["release_due"] and len(rows) == 9
    assert rows[-1]["monthly_change_pct"]["Food"] == "0.0"
    assert rows[6]["monthly_change_pct"]["Transport"] == "10.7"
    assert rows[4]["monthly_change_pct"]["Transport"] == "-2.6"
    return page


def main():
    check_fixtures()
    print("[PASS] fixture state and national changes")
    result = cli.lookup([])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert [r["area"] for r in result["results"]] == cli.CODES
    assert result["meta"]["total"] == 9 and result["meta"]["complete_page"]
    print("[PASS] live ABS household spending", result["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
