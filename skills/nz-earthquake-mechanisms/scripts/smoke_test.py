#!/usr/bin/env python3
"""Fixture checks, then one live event and one live search."""
from offline import live
from test_contract import check


def main() -> int:
    check()
    print("[PASS] fixture planes, missing values, dates, areas and errors")
    for arguments in (("event", "2016p858000"), ("search", "--limit", "5000")):
        data = live(*arguments)
        if data.get("error", {}).get("code") in (4, 5):
            print(f"[SKIP] {arguments[0]}: {data['error']['message']}")
            continue
        assert "error" not in data, data
        assert data["results"] and len(data["results"][0]["nodal_planes"]) == 2
        print(f"[PASS] live {arguments[0]}: {len(data['results'])} solution(s), newest {data['meta']['latest_data']}, "
              f"{data['meta'].get('skipped_count', 0)} unreadable")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
