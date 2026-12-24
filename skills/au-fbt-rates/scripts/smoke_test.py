#!/usr/bin/env python3
"""Check FBT tables from one ATO page."""
from datetime import date
from pathlib import Path

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"


def check_fixtures():
    page = (FIXTURES / "rates.html").read_text(encoding="utf-8")
    rows, _ = cli.parse_page(page, "2026", date(2026, 12, 23))
    assert rows[0]["record_keeping_exemption_aud"] == "10664"
    assert rows[0]["car_parking_threshold_aud"] == "11.03"
    return page


def main():
    check_fixtures()
    print("[PASS] fixture 2026 FBT thresholds")
    data = cli.lookup(["2027"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    row, = data["results"]
    assert row["fbt_year_ending"] == "2027-03-31" and row["fbt_percent"] == "47"
    print("[PASS] live 2027 FBT rates", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
