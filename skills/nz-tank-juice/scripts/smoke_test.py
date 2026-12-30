#!/usr/bin/env python3
"""Exercise offline menu shapes and one live price page."""
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"


def fixtures():
    listing = (FIXTURES / "menu.html").read_text(encoding="utf-8")
    page = (FIXTURES / "detail.html").read_text(encoding="utf-8")
    args = ["smoothie", "--product", "red-test", "--json"]

    def check(code, *pages, argv=args):
        with patch.object(cli, "fetch", side_effect=pages):
            doc = cli.lookup(argv)
        assert doc.get("error", {}).get("code", 0) == code, doc
        assert doc["meta"]["retrieved_at"].endswith("Z")
        return doc

    doc = check(0, listing, page)
    assert doc["meta"]["possibly_stale"] and doc["meta"]["section_total"] == 2
    assert doc["meta"]["latest_data"] == "2020-01-02T01:23:45+00:00"
    item, = doc["results"]
    assert item["name"] == "Red & White"
    assert item["prices"][-1] == {"label": "Full", "price_nzd": "3.50"}
    renamed = check(0, listing.replace("shop-item", "other", 1), argv=["smoothie"])
    assert renamed["meta"]["partial"] and renamed["results"][0]["slug"] == "blue-test"
    damaged = listing.replace("Blue Test", "")
    doc = check(0, damaged, argv=["smoothie"])
    assert doc["meta"]["partial"] and doc["meta"]["returned"] == 1
    assert doc["meta"]["skipped"][0]["slug"] == "blue-test"
    check(6, damaged, argv=["smoothie", "--product", "blue-test"])
    check(2, listing, argv=["smoothie", "--product", "missing"])
    check(2, argv=["other"])
    check(2, argv=["salad", "--product", "../red-test"])
    for bad in ("", listing[:-12], listing.replace("2020", "2099"), listing.replace("shop-item", "new"),
                listing.replace("</body>", '<a class="w-pagination-next">more</a></body>')):
        check(6, bad)
    for bad in (page.replace("Full", "Large"), page.replace("Red", "Pink"), page.replace("$1.00", ""),
                page.replace("$2.00", "$2.000"), page + page.replace("$1.00", "$5.00")):
        check(6, listing, bad)
    food = page.replace("Mini $1.00", "Wrap $4.50").replace("Half&nbsp;$2.00", "").replace("Full $3.50", "")
    assert cli.prices(food, "Red & White", "wrap") == [{"label": "Wrap", "price_nzd": "4.50"}]
    wrap_menu = listing.replace("Menu - Tank", "Wrap - Tank").replace(
        "</a></div>", '</a><div class="quick-view-description"><div>$&nbsp;5.00&nbsp;NZD</div>'
        '<h3>Red &amp; White</h3></div></div>', 1)
    wrap_args = ["wrap", "--product", "red-test", "--json"]
    doc = check(0, wrap_menu, food, argv=wrap_args)
    assert doc["results"][0]["prices"][0]["price_nzd"] == "4.50"
    assert "disagrees" in doc["meta"]["note"] and "5.00" not in str(doc), doc["meta"]["note"]
    same = check(0, wrap_menu.replace("5.00", "4.50"), food, argv=wrap_args)
    assert "disagrees" not in same["meta"]["note"]
    changed = check(0, wrap_menu.replace("NZD", "USD"), food, argv=wrap_args)
    assert "could not be compared" in changed["meta"]["note"]
    check(4, cli.nzfetch.Blocked("challenge"))
    check(5, cli.nzfetch.FetchError("timeout"))
    limited = check(4, listing, cli.nzfetch.RateLimited("HTTP 429", retry_after="120"))
    assert limited["error"]["retry_after"] == "120"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture listings, prices, stale and damaged pages, failures")
    doc = cli.lookup(["smoothie", "--product", "tank-mango", "--json"])
    code = doc.get("error", {}).get("code", 0)
    if code in (4, 5):
        print("[SKIP]", doc["error"]["message"])
    elif code:
        print("[FAIL]", doc["error"]["message"])
        raise SystemExit(1)
    else:
        row, = doc["results"]
        assert row["name"] == "Tank Mango" and len(row["prices"]) == 3
        print("[PASS] live smoothie menu and NZD prices by size")
