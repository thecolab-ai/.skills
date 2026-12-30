#!/usr/bin/env python3
"""Check both fixtures and one live schedule."""
import cli
from test_contract import check_fixtures


def main():
    check_fixtures()
    print("[PASS] fixture payment schedules, boundaries and errors")
    data = cli.lookup(["self-employed"])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return 0
    assert "error" not in data, data
    row, = data["results"]
    assert row["minimum_nzd_per_week"] and row["maximum_nzd_per_week"]
    print("[PASS] live IRD limits", row["start"], row["end"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
