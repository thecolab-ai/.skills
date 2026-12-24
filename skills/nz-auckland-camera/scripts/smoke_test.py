#!/usr/bin/env python3
"""Check listing identities and seller details."""
from datetime import date
from pathlib import Path

import cli

FIX = Path(__file__).resolve().parents[1] / "tests/fixtures"
PAGE = (FIX / "category.html").read_text(encoding="utf-8")
ITEM = (FIX / "item.html").read_text(encoding="utf-8")


def check_fixture():
    (first, second), skipped = cli.directory(PAGE)
    assert not skipped
    assert first["title"] == second["title"] and first["sku"] != second["sku"]
    row = cli.detail(ITEM, first["slug"], date(2026, 12, 1))
    assert row["price_nzd_incl_gst"] == "1234.00" and row["shutter_count"] == "9K"
    assert row["condition"] == "8/10" and row["includes"] is None


def main():
    check_fixture()
    print("[PASS] fixture unit identity, tax and condition")
    result = cli.lookup(["find", "used"])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["type"], error["message"])
        return 0 if skip else 1
    rows = result["results"]
    assert rows and result["meta"]["total"] == len(rows) + result["meta"]["skipped_count"]
    print(f"[PASS] live camera category returned {len(rows)} units, {result["meta"]["skipped_count"]} skipped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
