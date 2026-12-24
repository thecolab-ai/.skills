#!/usr/bin/env python3
"""Check offline and live national burner list."""
import cli
from test_contract import checks


def main():
    checks()
    print("[PASS] fixture identifiers, variants, notes and failures")
    data = cli.lookup([])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5) and "404" not in error["message"]:
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error["message"])
        return 1
    assert len(data["results"]) == data["meta"]["total"] > 0 and data["meta"]["paging_complete"]
    assert all(r["appliance"] for r in data["results"])
    print("[PASS] live burner listings", data["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
