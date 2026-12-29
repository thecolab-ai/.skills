#!/usr/bin/env python3
"""Offline parsing and a single live product check."""
import contextlib
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"
PAGE = (FIXTURES / "product.html").read_text()
SEARCH = ["search", "sofa bed", "--limit", "1"]
PRODUCT = ["product", "snuggle-sofa-bed"]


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



SAMPLE = json.loads((FIXTURES / "source-sample.json").read_text())


def fixture_checks():
    with patch.object(cli.nzfetch, "fetch_json", return_value=SAMPLE), patch.object(
            cli.nzfetch, "fetch_text", return_value=PAGE):
        code, doc = run(SEARCH)
        assert not code and doc["meta"]["total"] is None and not doc["meta"]["complete"]
        assert doc["results"][0]["handle"] == PRODUCT[1]
        code, doc = run(PRODUCT)
        assert not code and doc["meta"]["latest_data"] is None
        assert doc["meta"]["price_stock_as_of"] is None
        first, second = doc["results"]
        assert first["option"] == "Sleeper Chair Bed / Denim" and first["price_aud"] == "602.00"
        assert first["stock_label"] == "In Stock" and second["stock_label"] == "Pre-Order"
        assert second["sku"] == "CUSB-TW-LTGN-SET" and second["price_aud"] == "657.00"


def main():
    fixture_checks()
    print("[PASS] fixture: suggestions, different stock labels by colour")
    code, doc = run(PRODUCT)
    if code in (4, 5):
        print("[SKIP] live", doc["error"]["message"])
        return 0
    if code:
        print("[FAIL] live", doc["error"]["message"])
        return 1
    assert doc["results"] and any(row["price_aud"] and row["stock_label"] for row in doc["results"])
    print("[PASS] live Snuggle Sofa Bed", doc["meta"]["total"], "options")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
