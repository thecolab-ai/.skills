#!/usr/bin/env python3
"""Check October 2026 state tables before reading the latest release."""
from datetime import date
from pathlib import Path

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/release.html").read_text()
TODAY = date(2026, 12, 23)


def fixtures():
    data = cli.parse(SAMPLE, None, TODAY)
    assert data["meta"]["latest_data"] == "2026-10" and data["meta"]["released"] == "2026-12-01"
    assert data["meta"]["next_release"] == "2027-01-11"
    assert data["meta"]["total"] == len(data["results"]) == 9
    rows = {r["state"]: r for r in data["results"]}
    assert rows["NSW"]["seasonally_adjusted"]["total_dwellings"] == dict(count=3598, monthly_change_pct=-32.0)
    assert rows["NT"]["trend"]["total_dwellings"]["count"] == 96
    assert rows["TAS"]["trend"]["private_sector_houses"] is None
    assert rows["AUS"]["seasonally_adjusted"]["private_sector_houses"]["count"] == 10070


def main():
    fixtures()
    print("[PASS] fixture state, national and unpublished estimates")
    data = cli.lookup(["--json"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert len(data["results"]) == 9 and data["meta"]["complete"]
    assert all(r["trend"]["total_dwellings"]["count"] > 0 for r in data["results"])
    print("[PASS] live eight jurisdictions and national totals", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
