#!/usr/bin/env python3
"""Check a council consultation page live after exercising offline fixtures."""
import cli
from test_contract import checks


def main():
    checks()
    print("[PASS] fixture closing text, coverage and failures")
    data = cli.lookup(["whangarei"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5) and "404" not in error["message"]:
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    row = data["results"][0]
    assert row.get("title") or row["notice"]
    print("[PASS] live Whangārei", data["meta"]["returned"], "listings")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
