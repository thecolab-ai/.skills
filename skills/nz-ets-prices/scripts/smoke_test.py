#!/usr/bin/env python3
"""Fixture checks, then one live request per price series."""
from offline import live
from test_contract import check


def main() -> int:
    check()
    print("[PASS] fixture prices, date gaps, odd records and errors")
    for command in ("latest", "monthly", "trades"):
        data = live(command)
        if data.get("error", {}).get("code") in (4, 5):
            print(f"[SKIP] {command}: {data['error']['message']}")
            continue
        assert "error" not in data, data
        assert data["results"] and all(0 < r["price"] < 1000 for r in data["results"]), command
        print(f"[PASS] live {command}: {data['meta']['latest_data']}, NZ${data['results'][-1]['price']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
