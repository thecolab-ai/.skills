#!/usr/bin/env python3
"""Check Altronics product and a single live request."""
import contextlib
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

PAGE = (Path(__file__).resolve().parents[1] / "tests/fixtures/product.html").read_text()


def run(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = cli.main([*argv, "--json"])
    doc = json.loads(out.getvalue())
    assert doc["meta"]["source_url"].startswith(cli.ROOT)
    assert doc["meta"]["retrieved_at"].endswith("Z") and doc["meta"]["publisher"]
    if code:
        assert doc["error"]["code"] == code and doc["results"] == []
    return code, doc


ITEM = "z6302g-board"


def fixture_checks():
    with patch.object(cli.nzfetch, "fetch_text", return_value=PAGE):
        code, doc = run(ITEM)
        assert not code and doc["meta"]["latest_data"] is None
        assert doc["meta"]["each_aud"] == "189.00" and doc["meta"]["bulk_prices"] == []
        assert len(doc["results"]) == doc["meta"]["total_locations"] == 12
        assert doc["results"][0]["stock_label"] == "In Stock"
        assert doc["results"][3]["stock_label"] == "Low - Call"
        assert doc["results"][-1] == dict(location="Delivery", stock_label="Out of Stock")


def main():
    fixture_checks()
    print("[PASS] fixture: price and stock legend")
    code, doc = run("q1060-6000-count-autoranging-digital-multimeter")
    if code in (4, 5):
        print("[SKIP] live", doc["error"]["message"])
        return 0
    if code:
        print("[FAIL] live", doc["error"]["message"])
        return 1
    assert doc["meta"]["sku"] == "Q1060" and len(doc["results"]) == 12
    print("[PASS] live Q1060", doc["meta"]["each_aud"], "AUD")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
