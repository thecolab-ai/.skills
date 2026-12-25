#!/usr/bin/env python3
"""Check a trimmed discounted listing and one live shoe."""
import json
from pathlib import Path

import cli

ROOT = Path(__file__).resolve().parents[1] / "tests/fixtures"
PAGE = (ROOT / "shoe.html").read_text()
SEARCH = json.loads((ROOT / "source-sample.json").read_text())


def fixture():
    item, = cli.suggestions(SEARCH)
    assert item["handle"] == "sample-boot" and "price" not in item
    row = cli.shoe(PAGE, item["url"])
    assert row["displayed_nzd"] == "80.00"
    assert row["width"] == "Wide" and row["colour"] == "Black"
    assert row["promotion"] == "Discount already applied."
    assert row["sizes"] == [dict(size_eu="36", online_available=True),
                            dict(size_eu="37", online_available=False)]


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture applied discount and size buttons")
    data = cli.lookup(["shoe", "alberto-casual-boot-black-leather"])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        raise SystemExit(0 if skip else 1)
    shoe, = data["results"]
    assert shoe["sizes"] and shoe["displayed_nzd"]
    print("[PASS] live", shoe["title"], len(shoe["sizes"]), "sizes")
