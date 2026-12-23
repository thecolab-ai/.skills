#!/usr/bin/env python3
"""Check one fixture and one HTML page."""
import cli
from test_contract import check_fixture


def main():
    check_fixture()
    print("[PASS] fixture duration and names")
    data = cli.lookup(["--query", "kaka"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error)
        return 1
    assert data["meta"]["page_total"] >= 64
    assert len(data["results"]) >= 2 and all("Kākā:" in row["title"] for row in data["results"])
    print("[PASS] live DOC index and kākā song titles")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
