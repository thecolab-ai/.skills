#!/usr/bin/env python3
"""Check Winc product and a single live request."""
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


ITEM = "tape/86548040"


def fixture_checks():
    with patch.object(cli.nzfetch, "fetch_text", return_value=PAGE):
        code, doc = run(ITEM)
        assert not code and doc["meta"]["latest_data"] is None
        assert doc["meta"]["compatible_models"] == ["2174612", "S0784480"]
        assert doc["meta"]["sales_unit"] == "each" and doc["meta"]["guest_stock_label"] == "1011 in stock"
        assert doc["results"][2]["value"] == "12 mm x 7 M"


def main():
    fixture_checks()
    print("[PASS] fixture: Winc stock label and specifications")
    code, doc = run("winc-premium-carbon-neutral-copy-paper-a4-80gsm-white-carton-5-reams/25198200")
    if code in (4, 5):
        print("[SKIP] live", doc["error"]["message"])
        return 0
    if code:
        print("[FAIL] live", doc["error"]["message"])
        return 1
    assert doc["meta"]["product_code"] == "25198200" and doc["results"]
    print("[PASS] live 25198200", doc["meta"]["sales_unit"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
