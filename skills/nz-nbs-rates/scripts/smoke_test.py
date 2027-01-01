#!/usr/bin/env python3
"""Check NBS rates."""
from test_contract import check_fixture
from cli import lookup

if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture rate tables and errors")
    for kind, size in (("home", 3), ("terms", 1), ("savings", 2), ("business", 2)):
        data = lookup([kind])
        if data.get("error", {}).get("code") in (4, 5):
            print("[SKIP]", data["error"]["message"])
            break
        assert "error" not in data, data
        assert len(data["results"]) == data["meta"]["total"] == size
        assert not data["meta"]["partial"]
        print("[PASS] live", kind, size, data["meta"]["retrieved_at"])
