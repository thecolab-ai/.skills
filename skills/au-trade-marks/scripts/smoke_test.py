#!/usr/bin/env python3
"""Verify the public national record and its goods list."""
import cli
from test_contract import ARGS, fixtures


def main():
    fixtures()
    result = cli.run(ARGS)
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error)
        return 1
    row, = result["results"]
    assert row["number"] == ARGS[0] and row["dates"]["Filing"] == "2008-04-11"
    assert len(row["goods_and_services"]) == len(row["classes"]) > 0
    print("[PASS] live trade mark", row["number"], "classes", row["classes"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
