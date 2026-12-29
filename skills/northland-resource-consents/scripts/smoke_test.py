#!/usr/bin/env python3
"""Small Whangārei map query."""
import cli
from test_contract import fixtures


def main():
    fixtures()
    print("[PASS] fixture layers and paging")
    data = cli.lookup(["--bbox", "174.319,-35.729,174.3192,-35.7288", "--json"])
    if "error" in data:
        error = data["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    assert data["results"] and data["meta"]["paging_complete"]
    print("[PASS] live map features", data["meta"]["total"], data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
