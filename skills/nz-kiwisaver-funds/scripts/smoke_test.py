#!/usr/bin/env python3
"""Offline contracts and one live KiwiSaver fund."""
from test_contract import check_fixture
from cli import lookup


def main():
    check_fixture()
    print("[PASS] fixture paging, missing returns, fee and risk data, errors")
    data = lookup(["fund", "SCH10736/OFR10757/FND697"])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    assert "error" not in data, data
    row, = data["results"]
    assert row["scheme"] and row["annual_fee_on_nzd_40000"].endswith("%")
    assert data["meta"]["latest_data"] == row["returns_period_end"]
    print("[PASS] live KiwiSaver fund and reporting date", row["returns_period_end"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
