#!/usr/bin/env python3
"""One local parser check and one live title query."""
import cli
from test_contract import check_fixture


def main():
    check_fixture()
    print("[PASS] fixture title, label, content note, format and issue date")
    data = cli.lookup(["search", "Whale Rider"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error)
        return 1
    assert any(r["title"] == "Whale Rider" and r["label"] == "PG" and r["issued_on"]
               for r in data["results"])
    print("[PASS] live Whale Rider PG label and date")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
