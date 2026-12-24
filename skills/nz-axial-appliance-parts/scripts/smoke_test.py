#!/usr/bin/env python3
"""Check units and a live part search."""
import json
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/product.json").read_text())


def check_fixture():
    row = cli.product(SAMPLE)
    assert row["price_nzd"] == "23.10" and row["availability"] == "in-stock"
    assert row["name"] == "Dishwasher – Example 505"


def main():
    check_fixture()
    print("[PASS] fixture currency and stock label")
    result = cli.lookup(["search", "filter"])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["type"], error["message"])
        return 0 if skip else 1
    rows = result["results"]
    assert rows and any("filter" in r["name"].lower() for r in rows)
    print("[PASS] live filter", len(rows), "next", result["meta"]["next_page"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
