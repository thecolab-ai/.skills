#!/usr/bin/env python3
"""Check Daleys product and a single live request."""
import contextlib
import io
from datetime import date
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


BANANA = "banana-ducasse-fruit-tree-musa-acuminata-balbisiana.htm"


def fixture_checks():
    with patch.object(cli, "fetch_page", return_value=PAGE), patch.object(cli, "datetime") as clock:
        clock.now.return_value.date.return_value = date(2026, 12, 23)
        code, doc = run(cli.ROOT + BANANA)
        assert not code and doc["meta"]["total_offers"] == 3 and doc["meta"]["latest_data"] is None
        assert doc["meta"]["quarantine_areas"] == "QLD, WA, NSW Banana Zone"
        bulk, single, large = doc["results"]
        assert bulk["price_aud"] == "24.00" and bulk["special"].startswith("Buy 2+")
        assert bulk["sku"] == single["sku"] and not single["special"] and single["price_aud"] == "29.00"
        assert large["availability"] == "Sold Out" and large["pot_volume"] == "4L"
        assert large["propagation"] is None and large["height"] == "50-60cm"
        clock.now.return_value.date.return_value = date(2027, 1, 22)
        assert run(BANANA)[0] == 6


def main():
    fixture_checks()
    print("[PASS] fixture: Daleys offers, restrictions and expiry")
    code, doc = run("dwarf-apple-tropical-anna-tree.htm")
    if code in (4, 5):
        print("[SKIP] live", doc["error"]["message"])
        return 0
    if code:
        print("[FAIL] live", doc["error"]["message"])
        return 1
    assert "Tropical Anna" in doc["meta"]["plant"] and doc["results"]
    print("[PASS] live Tropical Anna", len(doc["results"]), "offers")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
