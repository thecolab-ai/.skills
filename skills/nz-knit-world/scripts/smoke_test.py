#!/usr/bin/env python3
"""Check listing and feed totals plus shade identity."""
import json
from pathlib import Path

import cli

FIX = Path(__file__).resolve().parents[1] / "tests/fixtures"
PAGE = (FIX / "collection.html").read_text(encoding="utf-8")
DATA = json.loads((FIX / "products.json").read_text(encoding="utf-8"))


def check_fixture():
    red, blue = cli.parse(DATA, cli.collection_count(PAGE))
    assert red["listed_available"] and not blue["listed_available"]
    assert blue["price_nzd"] == "10.00" and blue["url"].endswith("variant=22")
    assert red["ball_size_label"] == "Ball Size: 50g | Approx. 100m"


def main():
    check_fixture()
    print("[PASS] fixture colours, prices and units")
    result = cli.lookup(["--yarn", "Ashford"])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["type"], error["message"])
        return 0 if skip else 1
    rows = result["results"]
    assert rows and result["meta"]["returned"] == len(rows)
    print(f"[PASS] live Ashford collection matches {len(rows)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
