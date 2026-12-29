#!/usr/bin/env python3
"""Check product card parsing and probe one collection."""
from pathlib import Path

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"
PAGE = (FIXTURES / "source-sample.html").read_text()


def check_fixture():
    name, products, bad, following = cli.parse_page(PAGE, cli.BASE + "/collections/sample")
    assert name == "Sample cups" and len(products) == 2 and not bad
    assert following.endswith("?direction=next&cursor=abc%3D")
    assert products[0]["name"] == "Cup & saucer"
    assert products[0]["prices_nzd"] == "NZ$20.00 /each case (6) NZ$90.00 /$15.00 per unit"
    assert products[1]["labels"] == ["Sold Out"] and products[1]["prices_nzd"] == "NZ$25.00 /each"


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture case prices and sold-out label")
    try:
        items, _, _ = cli.directory()
        assert items
        print("[PASS] live collection sitemap")
        rows, meta = cli.prices(items.get("acme") or next(iter(items.values())), 1)
        assert rows and rows[0]["prices_nzd"] and meta["collection"]
        print("[PASS] live product prices")
    except cli.nzfetch.FetchError as exc:
        print(f"[SKIP] network error: {exc}")
