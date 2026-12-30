#!/usr/bin/env python3
"""Check the S50 summary."""
from test_contract import check_fixture
from cli import lookup

if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture S50 fixtures and errors")
    data = lookup([])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", data["error"]["message"])
    else:
        assert "error" not in data, data
        assert len(data["results"]) == data["meta"]["total"] == 10
        print("[PASS] live S50 10 groups", data["meta"]["retrieved_at"])
