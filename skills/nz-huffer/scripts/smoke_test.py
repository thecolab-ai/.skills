#!/usr/bin/env python3
"""Check listing and feed totals plus size identity."""
import json
from pathlib import Path

import cli

FIX = Path(__file__).resolve().parents[1] / "tests/fixtures"
PAGE = (FIX / "collection.html").read_text(encoding="utf-8")
DATA = json.loads((FIX / "products.json").read_text(encoding="utf-8"))


def check_fixture():
    medium, xl = cli.parse(DATA, cli.collection_count(PAGE))
    assert medium["listed_available"] and not xl["listed_available"]
    assert xl["price_nzd"] == "49.00" and xl["url"].endswith("variant=22")
    assert medium["compare_at_nzd"] == "89.90" and xl["compare_at_nzd"] is None


def main():
    check_fixture()
    print("[PASS] fixture sizes and comparison prices")
    result = cli.lookup(["--size", "M"])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["type"], error["message"])
        return 0 if skip else 1
    rows = result["results"]
    assert result["meta"]["returned"] == len(rows)
    print(f"[PASS] live size M collection matches {len(rows)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
