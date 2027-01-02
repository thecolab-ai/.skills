#!/usr/bin/env python3
"""Fixture checks, then one live request per page."""
from offline import live
from test_contract import check


def main() -> int:
    check()
    print("[PASS] fixture prices, fees, gaps and errors")
    for command, name, low, high in (("prices", "refill", 50, 600), ("fees", "Urgent delivery", 20, 1000)):
        data = live(command)
        if data.get("error", {}).get("code") in (4, 5):
            print(f"[SKIP] {command}: {data['error']['message']}")
            continue
        assert "error" not in data, data
        held = [r["amount_nzd"] for r in data["results"] if name in r["item"]]
        assert len(held) == 1 and low < held[0] < high, (command, held)
        print(f"[PASS] live {command}: {name} ${held[0]:.2f}, {data['meta']['total']} rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
