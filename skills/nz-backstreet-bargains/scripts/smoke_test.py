#!/usr/bin/env python3
"""Verify fabric units against fixtures and one product from a live search."""
from pathlib import Path
from unittest.mock import patch

import cli

FIX = Path(__file__).resolve().parents[1] / "tests/fixtures"
SEARCH = (FIX / "search.html").read_text(encoding="utf-8")
PRODUCT = (FIX / "product.html").read_text(encoding="utf-8")


def check_fixture():
    with patch.object(cli, "PAGE_SIZE", 1):
        rows, info = cli.search(SEARCH, "sample", 1)
    assert info["next_page"] == 2 and rows[0]["per"] == "metre"
    items, _ = cli.product(PRODUCT, rows[0]["url"])
    assert items[0]["in_stock"] and items[0]["options"] == ["Green"]
    assert items[0]["price_nzd"] == "10.00" and items[0]["minimum_order"] == "minimum order 50cm"


def main():
    check_fixture()
    print("[PASS] fixture unit, option and minimum")
    command = ["search", "homespun"]
    for action in ("search", "product"):
        result = cli.lookup(command)
        if "error" in result:
            error = result["error"]
            skip = error["code"] in (4, 5)
            print("[SKIP]" if skip else "[FAIL]", action, error["type"], error["message"])
            return 0 if skip else 1
        rows = result["results"]
        assert rows and result["meta"]["returned"] == len(rows)
        if action == "search":
            card = rows[0]
            command = ["product", card["handle"]]
        else:
            assert any(r["price_nzd"] == card["price_nzd"] and r["per"] == card["per"] for r in rows)
        print(f"[PASS] live {action} returned {len(rows)} rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
