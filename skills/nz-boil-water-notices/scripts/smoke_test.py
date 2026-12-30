#!/usr/bin/env python3
"""Check boil water notices live after exercising offline fixtures."""
import cli
from test_contract import checks


def main():
    checks()
    print("[PASS] fixture supplier sections, dates and failures")
    data = cli.lookup(["mackenzie"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5) and "404" not in error["message"]:
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    meta = data["meta"]
    assert meta["paging_complete"] and meta["total"] == len(data["results"]) + meta["skipped_count"]
    print("[PASS] live Mackenzie notice blocks", meta["returned"], "skipped", meta["skipped_count"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
