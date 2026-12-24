#!/usr/bin/env python3
"""Check both suspension tables and the latest monthly snapshot."""
from test_contract import check_fixture
from cli import lookup


def main():
    check_fixture()
    print("[PASS] fixture counts, type and duration, periods, gaps and network errors")
    data = lookup([])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    assert "error" not in data, data
    assert not data["meta"]["partial"] and data["results"][-1]["is_total"]
    assert data["results"][-1]["members"] > 0
    print("[PASS] live IRD suspensions", data["meta"]["period"], data["results"][-1]["members"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
