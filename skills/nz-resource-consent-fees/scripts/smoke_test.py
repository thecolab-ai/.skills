#!/usr/bin/env python3
"""Check a resource consent schedule live after exercising offline fixtures."""
import cli
from test_contract import checks


def main():
    checks()
    print("[PASS] fixture council schedules, pricing and failures")
    data = cli.lookup(["whangarei"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5) and "404" not in error["message"]:
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    row = data["results"][1]
    assert row["rows"][0]["fee"] and "notification" in row["section"]
    print("[PASS] live Whangārei", data["meta"]["latest_data"], data["meta"]["fee_rows"], "fee rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
