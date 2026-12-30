#!/usr/bin/env python3
"""Check a council grants index live after exercising offline fixtures."""
import cli
from test_contract import checks


def main():
    checks()
    print("[PASS] fixture grant rounds, times and failures")
    data = cli.lookup(["nelson"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5) and "404" not in error["message"]:
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert data["results"] or data["meta"]["total"] == 0
    print("[PASS] live Nelson", data["meta"]["total"], "rounds")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
