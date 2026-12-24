#!/usr/bin/env python3
"""Reduced Festool cards and a live listing check."""
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
CARDS = (ROOT / "tests/fixtures/cards.html").read_text()
PAGE = f"""<html><link rel="canonical" href="{cli.URL}" />
<p class="ft-seg-offer-h">Buy 01/10/2026 &ndash; 31/12/2026, claim within 30 days</p>
<p class="ft-seg-terms">All prices AUD and GST inclusive. ... qualifying purchases made 01/10/2026 – 31/12/2026.
... registered for the warranty first ... redemption form within 30 days of purchase, with a copy of the invoice.</p>
<span class="toolbar-number">3</span> Items
<ol class="products list items product-items">{CARDS}</ol></html>"""
TERMS = """<html><p>Redemption Period:<br>... claims must be ... www.festool.com.au/redemption within
14 days (2 weeks) of the campaign's end date.</p></html>"""


def invoke(*args, pages=(PAGE, TERMS), expected=0):
    with patch.object(cli.nzfetch, "fetch_text", side_effect=pages):
        doc = cli.lookup(list(args))
    assert doc.get("error", {}).get("code", 0) == expected, doc
    assert doc["meta"]["source_url"] == cli.URL and doc["meta"]["retrieved_at"].endswith("Z")
    return doc


def fixtures():
    doc = invoke()
    m = doc["meta"]
    assert m["total"] == m["returned"] == 3 and not m["partial"] and m["paging_complete"]
    assert m["purchase_start"] == "2026-10-01" and m["purchase_end"] == "2026-12-31"
    assert (m["offer_days_from_purchase"], m["terms_days_from_campaign_end"]) == (30, 14)
    assert m["final_claim_deadline"] is None and m["terms_url"] == cli.TERMS
    assert doc["results"][0]["button_label"] == "Backorder"
    item, = invoke("578297")["results"]
    assert item["price_aud"] == "1384.99" and item["button_label"] == "Add to Cart"


if __name__ == "__main__":
    fixtures()
    print("[PASS] reduced campaign and tool cards")
    data = cli.lookup([])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", data["error"]["message"])
    elif "error" in data or data["meta"]["partial"]:
        print("[FAIL] live", data.get("error", data["meta"]))
        raise SystemExit(1)
    else:
        print("[PASS] live tools", data["meta"]["returned"])
