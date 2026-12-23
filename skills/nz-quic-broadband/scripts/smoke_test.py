#!/usr/bin/env python3
"""Check the plans offline and with a single IRD request."""
from test_contract import check_fixture
from cli import lookup


def main():
    check_fixture()
    print("[PASS] fixture fibre plans, fees, and errors")
    data = lookup([])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    assert "error" not in data, data
    assert len(data["results"]) == data["meta"]["total"] == 6
    assert all(r["monthly_nzd"] and r["setup_nzd"] for r in data["results"])
    print("[PASS] live Quic plans, retrieval", data["meta"]["retrieved_at"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
