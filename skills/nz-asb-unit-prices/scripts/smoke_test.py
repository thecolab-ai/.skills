#!/usr/bin/env python3
"""Check both ASB tables."""
from test_contract import check_fixture
from cli import lookup

if __name__ == "__main__":
    check_fixture()
    print("[PASS] price fixtures and errors")
    for scheme, size in (("kiwisaver", 7), ("investment", 8)):
        data = lookup(["--scheme", scheme])
        if data.get("error", {}).get("code") in (4, 5):
            print("[SKIP]", data["error"]["message"])
            break
        assert "error" not in data, data
        assert len(data["results"]) == data["meta"]["total"] == size
        print("[PASS]", scheme, size, data["meta"].get("latest_data", "undated"))
