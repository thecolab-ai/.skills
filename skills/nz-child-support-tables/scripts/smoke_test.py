#!/usr/bin/env python3
"""Check IRD child support offline and with a single live request."""
from test_contract import check_fixture
from cli import lookup


def main():
    check_fixture()
    print("[PASS] fixture bands, rates and errors")
    data = lookup([])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    assert "error" not in data, data
    assert len(data["results"]) == data["meta"]["total"] == 12
    assert sum(r["age_group"] == "Children aged 13 and over" for r in data["results"]) == 6
    print("[PASS] live child support bands", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
