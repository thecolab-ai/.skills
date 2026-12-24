#!/usr/bin/env python3
"""Check ATO monthly rate tables and the financial-year boundary."""
from datetime import date
from pathlib import Path

import cli


def check_fixtures():
    page = (Path(__file__).resolve().parents[1] / "tests/fixtures/rates.html").read_text(encoding="utf-8")
    rows, meta = cli.parse_page(page, 2027, date(2026, 12, 23))
    assert meta["updated"] == "2026-12-15" and meta["latest_data"] == "2026-11"
    assert len(rows) == 19 * 5 and rows[date(2026, 11, 1), "NZD"]["average_per_aud"] == "1.2261"
    assert rows[date(2026, 7, 1), "PGK"]["quotes"] == 23
    return page


def main():
    check_fixtures()
    print("[PASS] fixture currency labels, monthly rates and pending month")
    for month, code in [("2026-06", "NZD"), ("2026-07", "PGK")]:
        result = cli.lookup([month, code])
        if "error" in result:
            error = result["error"]
            if error["code"] in (4, 5):
                print("[SKIP]", error["message"])
                return 0
            print("[FAIL]", error["message"])
            return 1
        row, = result["results"]
        assert row["code"] == code and row["quotes"] > 0 and result["meta"]["month"] == month
        print("[PASS] live ATO rates", code, month, row["average_per_aud"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
