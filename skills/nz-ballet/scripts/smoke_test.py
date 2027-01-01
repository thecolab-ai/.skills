#!/usr/bin/env python3
"""Check one fixture and one homepage."""
import cli
from test_contract import check_fixture


def main():
    check_fixture()
    print("[PASS] fixture NZ performance clocks")
    data = cli.lookup(["list"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error)
        return 1
    assert len(data["results"]) + data["meta"]["skipped_count"] == data["meta"]["total"]
    if not data["results"]:
        assert "None listed" in data["meta"]["warning"]
    print("[PASS] live shows", len(data["results"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
