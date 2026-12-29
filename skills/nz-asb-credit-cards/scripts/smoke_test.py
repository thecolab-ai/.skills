#!/usr/bin/env python3
"""Check ASB credit cards offline and with a single live request."""
from test_contract import check_fixture
from cli import lookup


def main():
    check_fixture()
    print("[PASS] fixture card fees, conditions and errors")
    data = lookup([])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    assert "error" not in data, data
    assert len(data["results"]) == data["meta"]["total"] == 4
    assert all(r["cash_advance_pa"] and r["purchase_pa"] for r in data["results"])
    print("[PASS] live ASB comparison", len(data["results"]), "cards")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
