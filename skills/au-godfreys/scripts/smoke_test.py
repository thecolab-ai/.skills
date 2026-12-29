#!/usr/bin/env python3
"""Check Godfreys product and a single live request."""
import contextlib
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

PAGE = (Path(__file__).resolve().parents[1] / "tests/fixtures/search.html").read_text()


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


SKU = "32201980"


def fixture_checks():
    with patch.object(cli, "fetch_search", return_value=PAGE) as fetch:
        code, doc = run(SKU)
        assert not code and doc["meta"]["total"] == 1 and doc["meta"]["latest_data"] is None
        row, = doc["results"]
        assert row["price_aud"] == "9.99" and row["title"] == "i-Vac Pets S40 HEPA Filter"
        assert not row["on_sale"] and row["availability_label"] is None
        badge = '<span class="badge badge--bottom-left">Sale</span>'
        fetch.return_value = PAGE.replace('price "', 'price price--on-sale"').replace(
            '</s>', '$19.00 AUD</s>').replace('</li>', badge * 2 + '</li>')
        code, doc = run(SKU)
        assert not code and doc["results"][0]["crossed_out_aud"] == "19.00"
        for label in ("Pre-order", "Sold out"):
            fetch.return_value = PAGE.replace('price "', 'price price--sold-out"').replace(
                '</li>', badge.replace("Sale", label) * 2 + '</li>')
            code, doc = run(SKU)
            assert not code and doc["results"][0]["availability_label"] == label


def main():
    fixture_checks()
    print("[PASS] fixture: search, prices, preorder and sold-out labels")
    code, doc = run("CD1203")
    if code in (4, 5):
        print("[SKIP] live", doc["error"]["message"])
        return 0
    if code:
        print("[FAIL] live", doc["error"]["message"])
        return 1
    assert doc["results"] and doc["meta"]["returned"] == len(doc["results"])
    print("[PASS] live CD1203", len(doc["results"]), "products")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
