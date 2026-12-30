#!/usr/bin/env python3
"""Check one fixture and one SRN snapshot."""
import cli
from test_contract import check_fixture


def main():
    check_fixture()
    print("[PASS] fixture ranks and station picks")
    data = cli.lookup(["top10"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error)
        return 1
    meta = data["meta"]
    assert data["results"] and len(data["results"]) + meta["skipped_count"] == 10
    print("[PASS] live tracks", len(data["results"]), "skipped", meta["skipped"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
