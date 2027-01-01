#!/usr/bin/env python3
"""Check RBNZ C12 tables offline and with a single live request."""
from test_contract import check_fixture
from cli import lookup


def main():
    check_fixture()
    print("[PASS] fixture card balances, units and errors")
    data = lookup([])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    assert "error" not in data, data
    assert len(data["results"]) == data["meta"]["total"] == 6
    assert not data["meta"]["partial"]
    print("[PASS] live RBNZ C12", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
