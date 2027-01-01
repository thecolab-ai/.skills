#!/usr/bin/env python3
"""Check RBNZ B7 tables offline and with a single live request."""
from test_contract import check_fixture
from cli import lookup


def main():
    check_fixture()
    print("[PASS] fixture loan yields and deposit costs, units and errors")
    data = lookup(["deposits"])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    assert "error" not in data, data
    assert len(data["results"]) == data["meta"]["total"] == 3
    print("[PASS] live RBNZ B7", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
