#!/usr/bin/env python3
"""Check the Australian Bureau of Statistics snapshot and one live response."""
from datetime import date
from pathlib import Path

import cli


def check_fixtures():
    page = (Path(__file__).resolve().parents[1] / "tests/fixtures/indicators.html").read_text(encoding="utf-8")
    rows = cli.parse_page(page, date(2026, 12, 23))
    assert len(rows) == 38 and rows[0]["change_previous_period"] == "0.3%"
    assert rows[3]["value"] == "-46,499" and rows[1]["change_previous_period"] == "na"
    assert "warning" in rows[9] and rows[9]["period"] == "June 2025"
    employed = next(r for r in rows if r["indicator"].startswith("Employed persons"))
    assert employed["unit"] == "'000" and employed["value"] == "14,731.1"
    return page


def main():
    check_fixtures()
    print("[PASS] fixture periods, scale, changes, missing markers and older series")
    result = cli.lookup(["indicators"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    rows = result["results"]
    assert len(rows) == result["meta"]["total"] == 38
    assert any(r["indicator"].startswith("Unemployment rate") and r["unit"] == "%" for r in rows)
    print("[PASS] live snapshot and unemployment units")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
