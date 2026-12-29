#!/usr/bin/env python3
"""One complete register request after the fixture checks."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture register filters, missing dates and damaged records")
    result = cli.run(["--json"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP] network error:", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    meta = result["meta"]
    assert meta["total"] == len(result["results"]) + meta["skipped_count"]
    assert any(item["url"].startswith(cli.REGISTER + "/") and item["date"] and item["company"]
               for item in result["results"])
    print("[PASS] live transactions and dates", meta["matched"], "readable,", meta["skipped_count"], "skipped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
