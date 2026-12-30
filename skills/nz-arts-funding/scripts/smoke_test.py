#!/usr/bin/env python3
"""Check one fixture and one funding calendar."""
import cli
from test_contract import check_fixture


def main():
    check_fixture()
    print("[PASS] fixture funding rounds")
    data = cli.lookup([])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error)
        return 1
    assert len(data["results"]) == data["meta"]["returned"]
    assert data["meta"]["total"] == len(data["results"]) + data["meta"]["skipped_count"]
    print("[PASS] live funding rounds", len(data["results"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
