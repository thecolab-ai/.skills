#!/usr/bin/env python3
"""Check fixture coverage and the published notices."""
import cli
from test_contract import checks


def main():
    checks()
    print("[PASS] fixture timestamps, partial restrictions, missing fields and outages")
    data = cli.lookup([])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5) and "404" not in error["message"]:
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error["message"])
        return 1
    assert data["meta"]["total"] == len(data["results"]) > 0
    assert all(r["updated"] and r["published_status"] and r["facility"] for r in data["results"])
    print("[PASS] live facility notices", data["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
