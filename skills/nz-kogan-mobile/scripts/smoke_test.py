#!/usr/bin/env python3
"""Check Kogan Mobile tables offline and with a single live request."""
from test_contract import check_fixture
from cli import lookup


def main():
    check_fixture()
    print("[PASS] fixture plan periods, offers and errors")
    data = lookup([])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    assert "error" not in data, data
    assert len(data["results"]) == data["meta"]["total"] == 7
    assert data["meta"]["price_date"] is None
    print("[PASS] live Kogan Mobile", data["meta"]["retrieved_at"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
