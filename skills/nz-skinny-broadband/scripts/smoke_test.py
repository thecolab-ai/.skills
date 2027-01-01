#!/usr/bin/env python3
"""Check Skinny broadband terms offline and with a single live request."""
from test_contract import check_fixture
from cli import lookup


def main():
    check_fixture()
    print("[PASS] fixture broadband plans, conditions and errors")
    data = lookup([])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    assert "error" not in data, data
    assert len(data["results"]) == data["meta"]["total"] == 7
    assert sum(r["service"] == "wireless" for r in data["results"]) == 3
    print("[PASS] live broadband plans", data["meta"]["retrieved_at"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
