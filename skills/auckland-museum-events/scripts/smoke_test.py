#!/usr/bin/env python3
"""Check one fixture and one calendar page."""
import cli
from test_contract import check_fixture


def main():
    check_fixture()
    print("[PASS] fixture calendar details and dates")
    data = cli.lookup([])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error)
        return 1
    assert data["meta"]["shown"] == len(data["results"]) > 0
    assert all(r["details"] and r["url"].startswith(cli.ROOT + "/visit/") for r in data["results"])
    print("[PASS] live calendar", data["meta"]["week_start"], data["meta"]["shown"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
