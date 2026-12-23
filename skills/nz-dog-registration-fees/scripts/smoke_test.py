#!/usr/bin/env python3
"""Check the fee layouts offline, then one live schedule."""
import cli
from test_contract import checks


def main():
    checks()
    print("[PASS] fixture Three council layouts, date rollovers and failures")
    data = cli.lookup(["whangarei"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5) and "404" not in error["message"]:
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert data["meta"]["total"] == len(data["results"]) == 6
    print("[PASS] live Whangārei fee year", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
