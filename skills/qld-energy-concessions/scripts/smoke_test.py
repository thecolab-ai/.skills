#!/usr/bin/env python3
"""Verify the daily rebate lookup and exercise all page layouts offline."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture daily and emergency schemes, conditions, rate integrity and errors")
    data = cli.lookup(["daily"])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    assert "error" not in data, data
    assert not data["meta"]["partial"] and data["meta"]["conditions"]
    assert {r["rebate"] for r in data["results"]} == set(cli.FUELS)
    print("[PASS] live daily energy rebates and conditions")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
