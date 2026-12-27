#!/usr/bin/env python3
"""Exercise collection and price guards offline."""
from contextlib import redirect_stdout
import io
import json
import re
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import assert_empty_text, audit_skill

ROOT = Path(__file__).resolve().parents[1]


def check_fixtures():
    source = (ROOT / "tests/fixtures/coffee.html").read_text(encoding="utf-8")

    def run(args=(), code=0, page=source):
        output = io.StringIO()
        with patch.object(cli.nzfetch, "fetch_text", side_effect=[page]), redirect_stdout(output):
            actual = cli.main([*args, "--json"])
        data = json.loads(output.getvalue())
        assert actual == code, data
        info = data["meta"]
        assert info["source_url"] == cli.SOURCE and info["retrieved_at"].endswith("Z")
        if code:
            assert not data["results"] and data["error"]["code"] == code
            return data["error"]
        assert info["total"] == len(data["results"]) and info["listed"] == 2
        assert info["paging_complete"] and info["latest_data"] is None and info["currency"] == "NZD"
        return data["results"]

    first, second = run()
    assert first["price_nzd"] == "15.00" and first["available"] is True
    assert second["price_nzd"] == "28.50" and second["available"] is False
    assert second["url"].endswith("/products/test-blend?variant=11")
    assert run(["--coffee", "blend", "--grind", "whole beans", "--weight", "500G"]) == [second]
    for key in ("--coffee", "--weight", "--grind"):
        run([key, "unknown"], 2)
        run([key, " "], 2)
    for old, new in (("NZD", "AUD"), ("</html>", ""), ("2020-", "2099-"),
                     ("</main>", '<a href="?page=2"></a></main>'), ('"Weight"', '"Pack"'),
                     ("test-blend", "changed"), ("value=\"11\"", 'value="10"'),
                     ('"available":true', '"available":"true"'), ('"price":1500', '"price":15'),
                     ("250g", "200g"), ("data-variant-name", "changed"),
                     ('"requires_selling_plan":false', '"requires_selling_plan":true'),
                     ("window.productData", "window.changed"), ('"price":2850', '"price":null')):
        run(code=6, page=source.replace(old, new, 1))
    run(code=6, page=source.replace("</html>", '<a href="?p=2">Next</a></html>'))
    # Recognised products, none of them a bag sold by grind and weight.
    others = re.sub(r"<(input|option)\b[^>]*data-variant-name[^>]*>", "", source).replace(
        '["Grind","Weight"]', '["Size"]').replace('["Grind", "Weight"]', '["Size"]')
    for args in ([], ["--coffee", "blend"]):
        assert "none as a bag" in run(args, 6, others)["message"]
    # The shop's own notice for the whole collection, with the damage its header always has.
    notice = '<div class="collection-empty"><p class="note">No products found</p></div>'
    around = ('<div class="collection-headings"><a href="#espresso-blends">Espresso Blends</a></div><div class="collection-wrap '
              'filtered-products js" rv-if="current.collection.products"><a rv-href="product.url">product.title</a> - Add to cart</div><p>We eat it for breakfast</p>')
    empty = re.sub("(<main[^>]*>).*(</main>)", lambda m: m[1] + around + notice + m[2], source, flags=re.S).replace(
        "<main", '<a href="/cart"><span>Cart</a><main')
    card = "<a href='/products/new'>New Blend</a> $20.00"
    run(code=6, page=empty.replace(" - Add to cart", card))
    with patch.object(cli.nzfetch, "fetch_text", return_value=empty):
        for args in ([], ["--coffee", "blend"]):
            answer = cli.lookup(args)
            assert answer["results"] == [] and "error" not in answer, answer
        assert_empty_text(cli.main, [], "Stock is unknown")
    for bad in ("<!--" + notice + "-->", "<template>" + notice + "</template>", "<div hidden>" + notice + "</div>",
                "<details><summary>More</summary>" + notice + "</details>", "<style>.note{display:none}</style>" + notice,
                notice + "<p>The search is still loading</p>", notice + "<div class='card'><a href='/products/new'>New Blend</a> $20.00</div>", notice + "<p>Unable to load results</p>",
                "<div hidden/>" + notice, notice + '<button data-href="?p=2">Next</button>', "<p><span>" + notice):
        run(code=6, page=empty.replace(notice, bad))
    run(code=6, page=re.sub("(<main[^>]*>).*(</main>)", r"\1\2", source, flags=re.S))
    run(code=6, page="")
    run(code=4, page=cli.nzfetch.Blocked("challenge"))
    run(code=5, page=cli.nzfetch.FetchError("timeout"))
    assert run(code=4, page=cli.nzfetch.RateLimited("HTTP 429", retry_after="25"))["retry_after"] == "25"


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawkes Bay 2026-27") == plain("Hawke’s Bāy 2026–27")
    assert plain("Turkiye") == plain("Türkiye") and not plain(" ’ ")
    report = audit_skill(ROOT)
    check_fixtures()
    report["checks"].append("coffee_variants")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
