#!/usr/bin/env python3
"""Check one directory entry live after exercising offline fixtures."""
import cli
from test_contract import checks


def main():
    checks()
    print("[PASS] fixture council directory and contact cards")
    data = cli.lookup(["Auckland"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5) and "404" not in error["message"]:
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    row, = data["results"]
    assert row["council"] == "Auckland Council" and row["phone"]
    print("[PASS] live Auckland profile", data["meta"]["latest_data"], data["meta"]["indexed"], "councils")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
