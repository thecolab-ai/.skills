#!/usr/bin/env python3
"""Verify sale cards and a linked listing."""
from pathlib import Path

import cli

FIX = Path(__file__).resolve().parents[1] / "tests/fixtures"
SALE = (FIX / "sale.html").read_text(encoding="utf-8")
PRODUCT = (FIX / "product.html").read_text(encoding="utf-8")


def check_fixture():
    card, = cli.sale(SALE)
    row = cli.detail(PRODUCT, card["product_id"])
    assert row["stock_units"] == 1 and row["price_nzd"] == card["price_nzd"] == "1495.00"
    assert row["struck_nzd"] == "1595.00" and row["warranty"] == "Warranty: 6 months"
    assert row["condition"].endswith("A Grade") and "Trackpad fault" in row["seller_text"]


def main():
    check_fixture()
    print("[PASS] fixture grade, fault and warranty")
    command = ["sale"]
    for action in ("sale", "product"):
        result = cli.lookup(command)
        if "error" in result:
            error = result["error"]
            skip = error["code"] in (4, 5)
            print("[SKIP]" if skip else "[FAIL]", action, error["type"], error["message"])
            return 0 if skip else 1
        rows = result["results"]
        assert rows and result["meta"]["returned"] == len(rows)
        if action == "sale":
            card = rows[0]
            command = ["product", card["product_id"]]
        else:
            assert rows[0]["price_nzd"] == card["price_nzd"] and rows[0]["seller_text"]
        print(f"[PASS] live {action} returned {len(rows)} rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
