#!/usr/bin/env python3
"""Check exact sizes, option coverage and displayed products."""
import json
from pathlib import Path

import cli

FIX = Path(__file__).resolve().parents[1] / "tests/fixtures"
PAGE = (FIX / "collection.html").read_text(encoding="utf-8")
DATA = json.loads((FIX / "products.json").read_text(encoding="utf-8"))
SHOP = (FIX / "shop.html").read_text(encoding="utf-8")
card = SHOP[SHOP.index("<div"):SHOP.index("</div>") + 6]
SHOP = SHOP.replace(card, "".join(card.replace("1", str(i)) for i in range(1, 18)))


def check_fixture():
    school = cli.schools(SHOP)[0]
    normal, petite = cli.parse(DATA, cli.handles(PAGE, school["url"]))
    assert normal["listed_available"] and not petite["listed_available"]
    assert petite["price_nzd"] == "26.00" and petite["url"].endswith("variant=22")
    assert normal["options"] == {"Size": "04", "Colour": "Blue"}


def main():
    check_fixture()
    print("[PASS] fixture schools, sizes and availability")
    result = cli.lookup(["riverhead", "--item", "polo"])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["type"], error["message"])
        return 0 if skip else 1
    rows = result["results"]
    assert rows and result["meta"]["returned"] == len(rows)
    print(f"[PASS] live school collection matches {len(rows)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
