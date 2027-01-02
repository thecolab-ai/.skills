#!/usr/bin/env python3
"""Fixture checks, then one live mark on a date with known equipment."""
from offline import live
from test_contract import check


def main() -> int:
    check()
    print("[PASS] fixture marks, dates, joins and errors")
    data = live("mark", "AUCK", "--date", "2015-06-01")
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live mark:", data["error"]["message"])
        return 0
    assert "error" not in data, data
    if data["meta"].get("unavailable"):
        print("[SKIP]", data["meta"]["notes"][0])
        return 0
    mark = data["results"][0]
    assert mark["antennas"][0]["model"] == "TRM57971.00" and mark["receivers"][0]["model"] == "TRIMBLE NETR9", mark
    print("[PASS] live AUCK equipment on 2015-06-01")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
