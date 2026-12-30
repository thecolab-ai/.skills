#!/usr/bin/env python3
"""NSW campground directory and live detail."""
import cli
from test_contract import check_fixture


def main():
    check_fixture()
    print("[PASS] fixture search and details")
    data = cli.lookup(["details", "the-basin-campground"])
    if "error" in data:
        error = data["error"]
        skipped = error["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", error["message"])
        return 0 if skipped else 1
    row, = data["results"]
    assert row["accommodation"]["Camping type"]
    print("[PASS] live", data["meta"]["total"], row["name"], row["park"], row["accommodation"].get("Number of campsites"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
