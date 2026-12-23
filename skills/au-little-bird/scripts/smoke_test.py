#!/usr/bin/env python3
"""Check source fixtures offline and one public product live."""
import contextlib
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
PRODUCT = ["product", "raspberry-pi-5", "--json"]
SEARCH = ["search", "raspberry pi 5", "--page", "2", "--per-page", "2", "--json"]


def run(argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = cli.main(argv)
    doc = json.loads(out.getvalue())
    assert doc["meta"]["source_url"].startswith(cli.PRODUCTS)
    assert doc["meta"]["retrieved_at"].endswith("Z") and doc["meta"]["publisher"]
    if code:
        assert doc["error"]["code"] == code and doc["results"] == []
    return code, doc


def fixture_checks():
    sample = json.loads(SAMPLE.read_text())
    with patch.object(cli.nzfetch, "fetch_json", return_value=sample["search"]):
        code, doc = run(SEARCH)
        assert code == 0 and doc["meta"]["total"] == 797
        assert doc["meta"]["has_more"] and not doc["meta"]["complete"]
        assert doc["results"][0]["handle"] == "raspberry-pi-500-plus"
    with patch.object(cli.nzfetch, "fetch_json", return_value=sample["detail"]):
        code, doc = run(PRODUCT)
        assert code == 0 and len(doc["results"]) == 5
        assert doc["meta"]["latest_data"] == "2026-02-23T23:50:00+11:00"
        assert doc["meta"]["price_stock_as_of"] is None
        first, second = doc["results"][:2]
        assert first["product_in_stock"] and not first["in_stock"] and first["available_quantity"] == 0
        assert second["sku"] == "RP-SC1642" and second["price_aud"] == 131.8


def main():
    fixture_checks()
    print("[PASS] fixture: second page, variant prices, stock and dates")
    code, doc = run(PRODUCT)
    if code in (4, 5):
        print("[SKIP] live:", doc["error"]["message"])
        return 0
    if code:
        print("[FAIL] live:", doc["error"]["message"])
        return 1
    assert doc["results"] and all(row["sku"] and row["price_aud"] > 0 for row in doc["results"])
    print("[PASS] live: Raspberry Pi 5 variants", len(doc["results"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
