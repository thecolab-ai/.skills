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
SEARCH = ["search", "daffodil", "--limit", "1"]
PRODUCT = ["product", "daffodil-yellow-trumpet"]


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
    with patch.object(cli, "fetch_json", return_value=SAMPLE), patch.object(
            cli, "fetch_text", return_value=PAGE):
        code, doc = run(SEARCH)
        assert not code and doc["meta"]["total"] is None and not doc["meta"]["complete"]
        assert doc["results"][0]["handle"] == PRODUCT[1]
        code, doc = run(PRODUCT)
        assert not code and doc["meta"]["latest_data"] is None
        assert doc["meta"]["price_stock_as_of"] is None
        first, second = doc["results"]
        assert first["option"] == "Pack of 25" and first["price_aud"] == "36.00"
        assert first["stock_label"] == "Pre-Order" and second["stock_label"] is None
        assert second["selector_label"] == "Sold Out" and not doc["meta"]["complete"]
        assert second["blocked_states"] == [] and second["price_aud"] == "11.90"


def main():
    fixture_checks()
    print("[PASS] fixture: suggestions, pre-order and unverified disabled packs")
    code, doc = run(PRODUCT)
    if code in (4, 5):
        print("[SKIP] live", doc["error"]["message"])
        return 0
    if code:
        print("[FAIL] live", doc["error"]["message"])
        return 1
    assert doc["results"] and any(row["price_aud"] and row["stock_label"] for row in doc["results"])
    print("[PASS] live Daffodil Yellow Trumpet", doc["meta"]["total"], "options")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
