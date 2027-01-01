#!/usr/bin/env python3
"""Verify fabric units against fixtures and one product from a live search."""
from pathlib import Path

import cli

FIX = Path(__file__).resolve().parents[1] / "tests/fixtures"
SEARCH = (FIX / "search.html").read_text(encoding="utf-8")
PRODUCT = (FIX / "product.html").read_text(encoding="utf-8")


def check_fixture():
    rows, info, skipped = cli.search(SEARCH, "wire", 1)
    assert not skipped and info["total"] == 2 and rows[0]["detail"] == "1m"
    products, _, skipped = cli.product(PRODUCT, rows[0]["url"])
    item = products[0]
    assert not skipped and item["sku"] == rows[0]["sku"]
    assert item["volume_prices"][1] == dict(buy_from=10, price_nzd_incl_gst="13.05")
    assert item["store_stock"] == {"Henderson": "Low Stock - call to confirm", "Albany": "Out of Stock"}


def main():
    check_fixture()
    print("[PASS] fixture volume price and stores")
    command = ["search", "SHPGA58-XLR"]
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
            assert rows[0]["sku"] == card["sku"] and rows[0]["volume_prices"]
        print(f"[PASS] live {action} returned {len(rows)} rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
