#!/usr/bin/env python3
"""Check one fixture and one weekly page."""
import cli
from test_contract import check_fixture


def main():
    check_fixture()
    print("[PASS] fixture chart ranks and dates")
    data = cli.lookup([])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error)
        return 1
    assert data["meta"]["source_total"] == len(data["results"]) == 30
    assert len({r["chart"] for r in data["results"] if r["rank"] == 1}) == 6
    print("[PASS] live six charts ending", data["meta"]["week_ending"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
