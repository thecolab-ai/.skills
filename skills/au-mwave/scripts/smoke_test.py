#!/usr/bin/env python3
"""Offline parsing and a bounded live search followed by a product check."""
import contextlib
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"
PAGE = (FIXTURES / "product.html").read_text()
SEARCH = ["search", "RTX 5070", "--limit", "1"]
PRODUCT = ["product", "msi-geforce-rtx-5070-gaming-trio-oc-12gb-video-card-ac81857"]


def run(argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = cli.main(argv + ["--json"])
    doc = json.loads(out.getvalue())
    assert doc["meta"]["source_url"].startswith(cli.SITE)
    assert doc["meta"]["retrieved_at"].endswith("Z") and doc["meta"]["publisher"]
    if code:
        assert doc["error"]["code"] == code and doc["results"] == []
    return code, doc


def fixture_checks():
    sample = json.loads((FIXTURES / "source-sample.json").read_text())
    with patch.object(cli.nzfetch, "fetch_json", return_value=sample):
        code, doc = run(SEARCH)
        assert not code and doc["meta"]["total"] is None and not doc["meta"]["complete"]
        assert doc["results"][0]["handle"] == PRODUCT[1]
    with patch.object(cli.nzfetch, "fetch_text", return_value=PAGE):
        code, doc = run(PRODUCT)
        assert not code and doc["meta"]["latest_data"] == "2026-08-26T22:19:53+10:00"
        assert doc["meta"]["price_stock_as_of"] is None
        row, = doc["results"]
        assert row["sku"] == "AC81857" and row["price_aud"] == "1599.00"
        assert row["stock_message"] == "Available at Supplier" and row["dispatch"] == "Ships within 6 - 10 days"


def main():
    fixture_checks()
    print("[PASS] fixture: search, single AUD offer and supplier stock")
    args = SEARCH
    for cmd in ("search", "product"):
        code, doc = run(args)
        if code in (4, 5):
            print("[SKIP] live", cmd, doc["error"]["message"])
            return 0
        if code:
            print("[FAIL] live", cmd, doc["error"]["message"])
            return 1
        row, = doc["results"]
        if cmd == "search":
            args = ["product", row["handle"]]
        else:
            assert row["price_aud"] and row["sku"] and row["stock_message"]
        print("[PASS] live", cmd, row["title"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
