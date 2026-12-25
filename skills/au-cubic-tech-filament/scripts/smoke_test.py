#!/usr/bin/env python3
"""Check reduced variant facts offline and one live collection."""
import contextlib
from datetime import datetime, timezone
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
PAGE = """<html><link rel="canonical" href="https://cubictech.com.au/collections/pla-filament" />
<script>Shopify.country = "AU"; Shopify.currency = {"active":"AUD","rate":"1.0"};</script>
<script type="application/json">{"product_count": 1, "filter_type":"tag"}</script></html>"""


def run(*args):
    with contextlib.redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"].startswith(cli.ROOT) and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return code, data


@patch.object(cli, "datetime", wraps=datetime)
def fixture_checks(clock):
    clock.now.return_value = datetime(2026, 12, 24, tzinfo=timezone.utc)
    with patch.object(cli.nzfetch, "fetch_text", return_value=PAGE), patch.object(cli.nzfetch, "fetch_json", return_value=SAMPLE):
        code, data = run("PLA")
        assert not code and data["meta"]["total_products"] == 1 and not data["meta"]["partial"]
        assert data["meta"]["latest_data"] is None
        black, white = data["results"]
        assert black["option"] == "Black" and black["available"] is True and black["price_aud"] == "21.56"
        assert black["url"].endswith("pla-filament-1-75?variant=25568980361")
        assert white["available"] is False and white["sku"] == "PLA0102"
        assert run("pla", "--search", "cold WHITE")[1]["results"] == [white]


if __name__ == "__main__":
    fixture_checks()
    print("[PASS] fixture option, SKU, price, availability and timestamp")
    code, data = run("petg")
    if code in (4, 5):
        print("[SKIP] live", data["error"]["message"])
    elif code:
        print("[FAIL] live", data["error"]["message"])
        raise SystemExit(1)
    else:
        assert data["meta"]["paging_complete"] and data["results"]
        assert all(r["url"].startswith(cli.ROOT + "/products/") and r["price_aud"] for r in data["results"])
        print("[PASS] live", len(data["results"]), "PETG variants, partial", data["meta"]["partial"])
