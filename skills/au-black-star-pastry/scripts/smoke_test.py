#!/usr/bin/env python3
"""Check portion labels and one live Black Star Pastry collection."""
from datetime import datetime, timezone
import json
from pathlib import Path

import cli

ROOT = Path(__file__).resolve().parents[1]
FEED = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
PAGE = """<html><link rel="canonical" href="https://blackstarpastry.com/collections/cakes">
<script>Shopify.country = "AU"; Shopify.currency = {"active":"AUD","rate":"1.0"};</script>
<span id="ProductCountDesktop">Showing 2 of 2 Products</span></html>"""
NOW = datetime(2026, 12, 24, tzinfo=timezone.utc)


def fixtures():
    total = cli.collection_total(PAGE, cli.ROOT + "/collections/cakes")
    rows, skipped = cli.parse(FEED, total, NOW)
    assert total == 2 and not skipped and len(rows) == 3
    assert rows[0]["price_aud"] == "13.00" and rows[0]["available"]
    assert rows[1]["option_fields"] == ["Size"] and rows[1]["option"] == "04 Portion (10x12cm)"
    assert not rows[1]["available"] and rows[1]["url"].endswith("sample-cake?variant=12")
    assert rows[2]["option"] == "Default Title"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture: sizes, product links and availability")
    doc = cli.lookup(["pastries"])
    if "error" in doc:
        if doc["error"]["code"] in (4, 5):
            print("[SKIP]", doc["error"]["message"])
        else:
            print("[FAIL]", doc["error"]["message"])
            raise SystemExit(1)
    else:
        meta = doc["meta"]
        assert meta["paging_complete"] and meta["verified_variants"] == len(doc["results"]) > 0
        assert all(r["price_aud"] and r["url"].startswith(cli.ROOT + "/products/") for r in doc["results"])
        print("[PASS] live pastries", meta["returned"], "options. Skips", meta["skipped_count"])
