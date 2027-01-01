#!/usr/bin/env python3
"""Check one council index live after exercising offline fixtures."""
import cli
from test_contract import checks


def main():
    checks()
    print("[PASS] fixture council listings and NZ dates")
    data = cli.lookup(["central-otago"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5) and "404" not in error["message"]:
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    if data["results"]:
        row = data["results"][0]
        assert row["title"] and row["listed_at"]
    print("[PASS] live Central Otago", data["meta"]["latest_data"], data["meta"]["indexed"], "notices")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
