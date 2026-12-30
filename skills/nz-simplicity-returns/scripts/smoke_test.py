#!/usr/bin/env python3
"""Check Simplicity performance."""
from test_contract import check_fixture
from cli import lookup

if __name__ == "__main__":
    check_fixture()
    print("[PASS] return fixtures and errors")
    for kind, size in (("investment", 11), ("kiwisaver", 6)):
        data = lookup([kind])
        if data.get("error", {}).get("code") in (4, 5):
            print("[SKIP]", data["error"]["message"])
            break
        assert "error" not in data, data
        assert len(data["results"]) == data["meta"]["total"] == size
        print("[PASS]", kind, size, data["meta"]["retrieved_at"])
