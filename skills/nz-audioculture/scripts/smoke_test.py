#!/usr/bin/env python3
"""Check one fixture and one music index."""
import cli
from test_contract import check_fixture


def main():
    check_fixture()
    print("[PASS] fixture profile credits and index links")
    data = cli.lookup(["search", "Split Enz", "--kind", "profile"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error)
        return 1
    assert data["meta"]["unique_pages"] >= 2000
    assert any(r["slug"] == "split-enz" for r in data["results"])
    print("[PASS] live music index", data["meta"]["unique_pages"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
