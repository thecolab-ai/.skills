#!/usr/bin/env python3
"""Check a visiting hours page live after exercising offline fixtures."""
import cli
from test_contract import checks


def main():
    checks()
    print("[PASS] fixture visiting rules, seasons and failures")
    data = cli.lookup(["palmerston-north"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5) and "404" not in error["message"]:
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert len(data["results"][0]["rules"]) == 3
    print("[PASS] live Palmerston North", data["meta"]["total"], "sections")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
