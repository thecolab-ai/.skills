#!/usr/bin/env python3
"""Check category and product examples offline, then one live model."""
import json
from pathlib import Path

import cli

DIR = Path(__file__).resolve().parents[1] / "tests/fixtures"
XML = (DIR / "categories.xml").read_text(encoding="utf-8")
SAMPLE = json.loads((DIR / "source-sample.json").read_text(encoding="utf-8"))


def check_fixture():
    category = cli.directory(XML)[0][0]["path"]
    preview, info = cli.preview(SAMPLE["category"], category)
    assert len(preview) == 2 and info["reported_counts"]["seoProductCount"] == 70
    path = preview[0]["url"].removeprefix(cli.ROOT)
    items, detail = cli.offers(SAMPLE["product"], path)
    assert items[0]["price_aud"] == preview[0]["preview_aud"] == "29.99"
    assert detail["model_id"] == "120" and items[1]["deactivated"] is True
    assert items[0]["ean"] == "0123456789012" and items[1]["price_aud"] == "35.00"


def main():
    check_fixture()
    print("[PASS] fixture preview and offer details")
    result = cli.lookup(["product", "/p/3-person-camping-tent-mh100-fresh-black-quechua-8576111.html"])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["type"], error["message"])
        return 0 if skip else 1
    assert result["meta"]["model_id"] == "8576111"
    assert result["results"][0]["seller"] and result["results"][0]["price_aud"]
    print("[PASS] live AUD price and seller")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
