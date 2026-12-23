#!/usr/bin/env python3
"""Exercise offline schedules and one live WA entry table."""
import cli
from test_contract import check_fees


def main():
    check_fees()
    print("[PASS] fixture totals, exceptions, fees, dates and errors")
    result = cli.run(["entry", "--json"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP] " + error["message"])
            return 0
        print("[FAIL] " + error["message"])
        return error["code"]
    meta = result["meta"]
    assert meta["total"] == len(result["results"]) == 3 and meta["exceptions"]
    assert meta["park_count"] == len(meta["parks_listed"]) > 0
    print(f'[PASS] live {meta["park_count"]} parks on entry fee page dated {meta["latest_data"]}')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
