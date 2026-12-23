#!/usr/bin/env python3
"""Check a synthetic branch and a live public clearing code."""
from test_contract import check_fixture
from cli import lookup


def main():
    check_fixture()
    print("[PASS] fixture edition, codes, paging and failures")
    data = lookup(["010034"])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    assert "error" not in data, data
    row, = data["results"]
    assert row["national_clearing_code"] == "010034" and row["bank_name"]
    print("[PASS] live register", data["meta"]["latest_data"], data["meta"]["register_total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
