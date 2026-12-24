#!/usr/bin/env python3
"""Read synthetic fixtures, then check one collection and one plant."""
from pathlib import Path

import cli

ROOT = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
GRID = (ROOT / "collection.html").read_text(encoding="utf-8")
PLANT = (ROOT / "plant.html").read_text(encoding="utf-8")


def check_fixture():
    first, second = cli.cards(GRID)
    assert first["card_price_nzd"] == "12.00"
    assert second["stock_label"] == "Sold out"
    offer, = cli.offers(PLANT, first["url"])
    assert offer["option"] == "2L Pot" and offer["availability"] == "InStock"


def main():
    check_fixture()
    print("[PASS] fixture hidden card, price and single offer")
    for args in (["category", "lavender"], ["plant", "perennials/lavender-hidcote-2"]):
        result = cli.lookup(args)
        if "error" in result:
            error = result["error"]
            skip = error["code"] in (4, 5)
            print("[SKIP]" if skip else "[FAIL]", args[0], error["type"], error["message"])
            return 0 if skip else 1
        rows = result["results"]
        assert rows and len(rows) == result["meta"]["total"]
        assert rows[0]["title"] and rows[0]["url"].startswith(cli.ROOT)
        print(f"[PASS] live {args[0]} returned {len(rows)} rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
