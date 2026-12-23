#!/usr/bin/env python3
"""Check all three ABS summary tables offline and live."""
from pathlib import Path

import cli


def check_fixtures():
    page = (Path(__file__).resolve().parents[1] / "tests/fixtures/2000.html").read_text(encoding="utf-8")
    row = cli.parse_page(page, "2000")
    assert row["people"] == 27936 and row["families"] == 5832
    assert row["median_age_years"] == 32 and row["median_rent_aud_per_week"] == 625
    assert row["median_household_income_aud_per_week"] == 2225
    return page


if __name__ == "__main__":
    check_fixtures()
    print("[PASS] fixture 2021 POA2000 population, families and housing")
    data = cli.lookup(["3000"])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        raise SystemExit(0 if skip else 1)
    row = data["results"][0]
    assert row["area_code"] == "POA3000" and row["people"] > 0
    print("[PASS] live", row["area"], row["people"], "people", data["meta"]["latest_data"])
