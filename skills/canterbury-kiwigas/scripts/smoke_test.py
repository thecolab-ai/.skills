#!/usr/bin/env python3
"""Check KiwiGas fixtures and live depot prices."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture depot prices, boundaries and errors")
    data = cli.lookup(["rangiora"])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    assert "error" not in data, data
    assert data["meta"]["total"] == len(data["results"])
    assert all(r["listed_nzd"] and r["bottle_size"] for r in data["results"])
    print("[PASS] live KiwiGas", data["meta"]["total"], "prices")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
