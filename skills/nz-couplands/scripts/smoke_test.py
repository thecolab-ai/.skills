#!/usr/bin/env python3
"""Exercise offline range fixtures and a single live product range."""
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"


def fixtures():
    root = (FIXTURES / "categories.html").read_text(encoding="utf-8")
    page = (FIXTURES / "products.html").read_text(encoding="utf-8")

    def check(code, reply, *args):
        with patch.object(cli, "fetch", side_effect=[reply]):
            doc = cli.lookup([*args, "--json"])
        assert doc.get("error", {}).get("code", 0) == code, doc
        assert doc["meta"]["retrieved_at"].endswith("Z") and "9.87" not in str(doc)
        return doc

    assert check(0, root)["results"][0]["path"] == "test"
    bread = root.replace('/our-foods/', '/our-foods/bread/').replace(
        '</html>', '<ul class="dd-menu"><li><a href="' + cli.ROOT + 'bread/extra/">Extra</a></li></ul></html>')
    assert check(0, bread, "bread")["results"][0]["path"] == "bread/extra"
    check(6, page.replace("<section", "<!--<section").replace("</section>", "</section>-->"), "test")
    doc = check(0, page, "test")
    assert doc["meta"]["page_total"] == 2 and not doc["meta"]["partial"]
    pack, single = doc["results"]
    assert pack["price_nzd"] == "8.12" and pack["name"] == "One & Two 4pk"
    assert pack["purchasing_options"] == ["click & ship", "click & collect"]
    assert single["price_nzd"] is None and single["purchasing_options"] == ["in-store only"]
    qualified = page.replace('<span class="price">', '<span class="price">From: ')
    assert check(0, qualified, "test", "--search", "4PK")["results"][0]["price_basis"] == "from"
    for old, new in (("8.12", "8.12<sup>2</sup>"), ("8.12", "0.00"), ("show-price", "other"),
                     ("8.12", "9.00 8.12"), ("example-pack/", "example-pack/?add-to-cart=123"),
                     ("delivery", "other")):
        bad = page.replace(old, new, 1)
        doc = check(0, bad, "test")
        assert doc["meta"]["partial"] and doc["meta"]["skipped"][0]["name"] == pack["name"]
        assert doc["results"] == [single]
        check(6, bad, "test", "--search", "4pk")
    check(2, page, "test", "--search", "nowhere")
    check(2, page, "../other")
    check(2, page, "test?add-to-cart=1")
    for bad in ("", page[:-12], page.replace("test/", "other/"), page.replace("</html>", '<a rel="next"></a></html>')):
        check(6, bad, "test")
    missing = cli.nzfetch.FetchError("Not found")
    missing.status = 404
    check(2, missing, "unknown")
    check(5, missing)
    check(4, cli.nzfetch.Blocked("challenge"))
    check(5, cli.nzfetch.FetchError("timeout"))
    limited = check(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="120"))
    assert limited["error"]["retry_after"] == "120"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture categories, prices, purchasing labels and errors")
    doc = cli.lookup(["bread/daily-fresh", "--json"])
    code = doc.get("error", {}).get("code", 0)
    if code in (4, 5):
        print("[SKIP]", doc["error"]["message"])
    elif code:
        print("[FAIL]", doc["error"]["message"])
        raise SystemExit(1)
    else:
        assert any(row["price_nzd"] and row["purchasing_options"] for row in doc["results"])
        print("[PASS] live bakery range with prices and purchasing labels")
