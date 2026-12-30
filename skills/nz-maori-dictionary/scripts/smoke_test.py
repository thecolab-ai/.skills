#!/usr/bin/env python3
"""Check one fixture and one Te Aka word."""
import cli
from test_contract import check_fixture


def main():
    check_fixture()
    print("[PASS] fixture senses and search limits")
    data = cli.lookup(["word", "10062"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error)
        return 1
    assert data["results"][0]["headword"] == "whānau" and data["results"][0]["senses"]
    print("[PASS] live entries", len(data["results"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
