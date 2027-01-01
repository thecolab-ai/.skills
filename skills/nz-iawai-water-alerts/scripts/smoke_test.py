#!/usr/bin/env python3
"""Check both banner layouts and a live Hamilton alert."""
import cli
from test_contract import checks


def main():
    checks()
    print("[PASS] fixture area, badge, reference and error checks")
    data = cli.lookup(["hamilton"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5) and "404" not in error["message"]:
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    row, = data["results"]
    assert row["area"] == "Hamilton City" and row["headline"]
    print("[PASS] live Hamilton City", row["displayed_level"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
