#!/usr/bin/env python3
"""Check product counts and model mentions and a single live request."""
import contextlib
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

PAGE = (Path(__file__).resolve().parents[1] / "tests/fixtures/product.html").read_text()


SEARCH = (Path(__file__).resolve().parents[1] / "tests/fixtures/search.html").read_text()
QUERY = ["search", "TN2530", "--page", "2"]
PRODUCT = ["product", "brother-tn-2530-black-toner-cartridge-2-pack", "--printer", "HL-L2445DW"]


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


def fixture_checks():
    with patch.object(cli, "fetch", return_value=PAGE):
        code, doc = run(*PRODUCT)
        assert not code and doc["meta"]["latest_data"] is None
        row, = doc["results"]
        assert row["price_aud"] == "193.33" and row["quick_sku"] == row["details_sku"] == "TN-2530X2"
        assert row["description_mention"] and row["suitable_printers_mention"] is False
    with patch.object(cli, "fetch", return_value=SEARCH):
        code, doc = run(*QUERY)
        assert not code and doc["meta"]["total"] == 13 and doc["meta"]["paging_complete"]
        assert len(doc["results"]) == 1 and doc["results"][0]["handle"] == PRODUCT[1]


def main():
    fixture_checks()
    print("[PASS] fixture: second page, pricing and contradictory printer fields")
    code, doc = run("search", "TN2530")
    if code in (4, 5):
        print("[SKIP] live", doc["error"]["message"])
        return 0
    if code:
        print("[FAIL] live", doc["error"]["message"])
        return 1
    assert doc["meta"]["total"] >= len(doc["results"]) > 0
    print("[PASS] live TN2530", doc["meta"]["total"], "products")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
