#!/usr/bin/env python3
"""Fixture checks, then the newest live alerts and the first one's page: two requests or three."""
from test_base import live
from test_contract import check_all


def main() -> int:
    check_all()
    print("[PASS] fixture list, search, faults, alert and input errors")
    answer = live("newest alerts", "alerts", "--limit", "5")
    if answer:
        rows = answer["results"]
        assert len(rows) == 5 and rows == sorted(rows, key=lambda r: r["published"], reverse=True) and "partial" not in answer["meta"], answer
        print(f"[PASS] live newest alerts, {rows[0]['published']} back to {rows[-1]['published']}")
        one = live("one alert", "alert", rows[0]["url"])
        if one:
            assert one["results"][0]["published"][:10] == rows[0]["published"] and one["results"][0]["summary"], one
            print(f"[PASS] live alert page agrees with the list, TLP {one['results'][0]['tlp']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
