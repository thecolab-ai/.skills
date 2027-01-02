#!/usr/bin/env python3
"""Fixtures first, then the live workbook."""
from fake_site import live
from test_contract import check_fixtures


def main() -> int:
    check_fixtures()
    print("[PASS] fixture workbook, filters, bad records and failures")
    data = live("find", "--code", "NZAKL")
    if data is None:
        return 0
    assert data["meta"]["published"] >= 250, data["meta"]
    assert any("PORTS OF AUCKLAND" in row["premises"].upper() for row in data["results"]), data["results"]
    print(f"[PASS] live workbook as at {data['meta']['latest_data']} has {data['meta']['published']} premises")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
