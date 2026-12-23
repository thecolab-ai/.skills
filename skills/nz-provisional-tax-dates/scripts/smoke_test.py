#!/usr/bin/env python3
"""Check the schedules offline and with a single IRD request."""
from test_contract import check_fixture
from cli import lookup


def main():
    check_fixture()
    print("[PASS] fixture payment schedules, conditions, and errors")
    data = lookup([])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    assert "error" not in data, data
    assert len(data["results"]) == data["meta"]["total"] == 4
    assert all(r["conditions"] and r["instalments"] for r in data["results"])
    print("[PASS] live IRD schedules", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
