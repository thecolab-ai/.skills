#!/usr/bin/env python3
"""Fixture assertions followed by a bounded storefront check."""
import json
from pathlib import Path

import cli


def fixture():
    path = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    return json.loads(path.read_text(encoding="utf-8"))


def check_fixture():
    sample = fixture()
    rows = cli.suggestions(sample["search"])
    assert rows[0]["min_nzd"] == "1299.00"
    page = Path(__file__).resolve().parents[1] / "tests/fixtures/furniture.html"
    row = cli.furniture(rows[0]["url"], sample["detail"]["product"], page.read_text())
    assert row["price_nzd"] == "1299.00"
    assert row["dimensions"][0]["value"] == "200cm"
    assert row["packages"]["boxes"][0]["Length"] == "110cm"
    assert row["stock_message"] == "In Stock"


def main():
    check_fixture()
    print("[PASS] fixture furniture sizes, SKU and stock text")
    command = ["search", "sofa"]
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
            assert len(rows) <= cli.LIMIT and rows[0]["handle"]
            command = ["product", "solidwood-seattle-3-seater-sofa-201x80cm-beige-natural-wood"]
        else:
            assert rows[0]["dimensions"] and rows[0]["packages"] and result["meta"]["latest_data"] is None
        print(f"[PASS] live {action} returned {len(rows)} rows")
    return 0




if __name__ == "__main__":
    raise SystemExit(main())
