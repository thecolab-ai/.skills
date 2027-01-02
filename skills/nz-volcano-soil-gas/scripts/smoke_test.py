#!/usr/bin/env python3
"""Fixture checks, then one live survey with a known highest reading."""
from offline import live
from test_contract import OUTER, check


def main() -> int:
    check()
    print("[PASS] fixture surveys, readings, blanks and errors")
    data = live("survey", OUTER, "--highest", "co2", "--limit", "1")
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live survey:", data["error"]["message"])
        return 0
    assert "error" not in data, data
    assert data["meta"]["measurements_in_survey"] == 207 and data["results"][0]["co2_g_m2_day"] == 30.49, data
    print("[PASS] live survey", OUTER, "has 207 measurements, highest CO2 30.49 g/m2/day")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
