#!/usr/bin/env python3
"""Check a beach mobility notice live after exercising offline fixtures."""
import cli
from test_contract import checks


def main():
    checks()
    print("[PASS] fixture notices, locations and failures")
    data = cli.lookup(["tauranga"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5) and "404" not in error["message"]:
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert data["results"][0]["text"] and data["results"][-1]["locations"]
    print("[PASS] live Tauranga", data["meta"]["total"], "sections")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
