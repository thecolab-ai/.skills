#!/usr/bin/env python3
"""Check reduced shop and product HTML, then a live product."""
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures"
SHOP = (FIXTURES / "shop.html").read_text()
SAND = (FIXTURES / "sandy.html").read_text()
SAND_SLUG = "jeffries-sandy-soil"


def invoke(*args, pages=(SHOP, SAND), expected=0):
    with patch.object(cli, "fetch", side_effect=pages):
        doc = cli.lookup(list(args))
    assert doc.get("error", {}).get("code", 0) == expected, doc
    assert doc["meta"]["source_url"].startswith(cli.SHOP) and doc["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert not doc["results"]
    return doc


def fixture_checks():
    listing = invoke()
    assert listing["meta"]["total"] == 2 and listing["meta"]["paging_finished"]
    assert listing["results"][0]["price_aud"] == "72.00"
    data = invoke(SAND_SLUG)
    assert not data["meta"]["partial"] and data["meta"]["latest_data"].startswith("2026-04-07")
    row, = data["results"]
    assert row["price_aud"] == "36.00" and row["basis"] == "per unit" and row["quantity_per_unit"] == "1/2 Tonne"


if __name__ == "__main__":
    fixture_checks()
    print("[PASS] reduced pages")
    doc = cli.lookup([SAND_SLUG])
    if doc.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", doc["error"]["message"])
    elif "error" in doc or doc["meta"]["partial"]:
        print("[FAIL] live", doc.get("error", doc["meta"]))
        raise SystemExit(1)
    else:
        print("[PASS] live", doc["meta"]["total"], "products, Sandy Soil", doc["results"][0]["quantity_per_unit"])
