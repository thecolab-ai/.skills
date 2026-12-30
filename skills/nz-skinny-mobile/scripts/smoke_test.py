#!/usr/bin/env python3
"""Check Skinny fixtures and one live table."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture plan periods, boundaries and errors")
    data = cli.lookup([])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    assert "error" not in data, data
    assert data["results"] and data["meta"]["total"] == len(data["results"])
    assert {r["period"] for r in data["results"]} == {v[0] for v in cli.PERIODS.values()}
    print("[PASS] live Skinny cards", data["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
