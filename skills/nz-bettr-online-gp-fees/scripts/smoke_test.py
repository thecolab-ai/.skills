#!/usr/bin/env python3
"""Fixture checks, then one live run of each command."""
from offline import live
from test_contract import check


def main() -> int:
    check()
    print("[PASS] fixture prices, conflicts, hours, gaps and errors")
    for command, least in (("prices", 10), ("hours", 1)):
        data = live(command)
        if data.get("error", {}).get("code") in (4, 5):
            print(f"[SKIP] {command}: {data['error']['message']}")
            continue
        assert "error" not in data, data
        assert len(data["results"]) >= least, command
        print(f"[PASS] live {command}: {len(data['results'])} rows, page changed {data['meta'].get('latest_data')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
