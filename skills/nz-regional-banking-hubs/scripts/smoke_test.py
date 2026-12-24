#!/usr/bin/env python3
"""Check ASB hub listings offline and with a single live request."""
from test_contract import check_fixture
from cli import lookup


def main():
    check_fixture()
    print("[PASS] fixture hub hours, conditions and errors")
    data = lookup([])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    assert "error" not in data, data
    assert data["results"] and len(data["results"]) + data["meta"].get("skipped", 0) == data["meta"]["total"]
    print("[PASS] live ASB directory", len(data["results"]), "locations")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
