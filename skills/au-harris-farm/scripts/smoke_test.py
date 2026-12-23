#!/usr/bin/env python3
"""Check the price mapping offline before a single bounded live search."""
from pathlib import Path
from unittest.mock import patch

import cli


def check_fixture():
    doc = (Path(__file__).resolve().parents[1] / "tests/fixtures/search.html").read_text()
    with patch.object(cli.nzfetch, "fetch_text", return_value=doc):
        data = cli.request(["search", "fruit", "--store", "South"])
        assert data["meta"]["store"] == {"id": "48", "name": "South"}
        assert data["meta"]["data_date"] is None
        assert data["meta"]["retrieved_at"].endswith("Z")
        assert data["meta"]["source_url"].startswith(cli.SEARCH + "?")
        assert data["results"] == [{
            "name": "Fruit & Nuts 400g", "sku": "123", "price_aud": "0.96",
            "listed_available": False, "url": cli.ROOT + "/products/fruit-123",
        }]
        assert cli.request(["stores"])["meta"]["total"] == 2
    return doc


def main():
    check_fixture()
    print("[PASS] fixture: location mapping, price, listing and provenance")
    data = cli.request(["search", "banana", "--store", "Manly"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live:", error["message"])
            return 0
        print("[FAIL] live:", error["message"])
        return 1
    assert data["meta"]["total"] >= len(data["results"]) > 0
    assert any("banana" in row["name"].casefold() and row["price_aud"] for row in data["results"])
    print("[PASS] live: banana price listed for Manly")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
