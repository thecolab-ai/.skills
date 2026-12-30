#!/usr/bin/env python3
"""Check product index, sale labels, shop notice and option integrity offline."""
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]


def check_fixtures():
    fixtures = ROOT / "tests/fixtures"
    index = (fixtures / "products.xml").read_text(encoding="utf-8")
    page = (fixtures / "product.html").read_text(encoding="utf-8")

    def run(code=0, args=("price", "sample-pack"), xml=index, html=page):
        with patch.object(cli, "MIN_PRODUCTS", 1), patch.object(cli, "fetch_text", side_effect=[xml, html]):
            data = cli.lookup(args)
        assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
        if code:
            assert not data["results"] and data["error"]["code"] == code, data
            if code == 6 and data["meta"].get("skipped"):
                assert data["meta"]["skipped_count"] == len(data["meta"]["skipped"])
            return data["error"]
        assert "error" not in data, data
        assert data["meta"]["paging_complete"] and data["meta"]["total"] == len(data["results"])
        return data

    blank = index.split("</url>")[0] + "</url></urlset>"
    run(6, args=["find", "pack"], xml=blank.replace("lastmod", "date"))
    run(6, args=["price", "sample-pack"], xml=blank)
    run(6, args=["find", "pack"], xml=blank)
    replies = [(index.encode(), "text/xml", cli.INDEX), (page.encode(), "text/html", cli.BASE + "/shop/")]
    with patch.object(cli, "MIN_PRODUCTS", 1), patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies):
        assert cli.lookup(["price", "sample-pack"])["error"]["code"] == 6
    data = run()
    assert data["meta"]["shop_notice"] == "Closed for orders"
    assert data["results"] == [{"price_nzd": "4.90", "options": {"Weight": "250g"}},
                               {"price_nzd": "9.00", "options": {"Weight": "500g"}}]
    assert run(args=["price", " Sāmple–Pack "])["results"] == data["results"]
    decimal = index.replace("sample-pack", "sample-pack-1-6kg")
    assert run(args=["find", "1.6kg sample"], xml=decimal)["results"][0]["slug"] == "sample-pack-1-6kg"
    bad_item = '<url><loc>https://meatdirect.co.nz/product/bad-pack/</loc><lastmod/></url>'
    mixed = index.replace("</urlset>", bad_item + "</urlset>")
    partial = run(args=["find", "pack"], xml=mixed)
    assert partial["meta"]["skipped"] == ["bad-pack (index row 3)"]
    assert partial["meta"]["skipped_count"] == 1 and partial["results"][0]["slug"] == "sample-pack"
    assert run(xml=mixed)["results"] == data["results"]
    with patch.object(cli, "MIN_PRODUCTS", 1), patch.object(cli, "fetch_text", return_value=mixed):
        miss = cli.lookup(["price", "bad-pack"])
    assert miss["error"]["code"] == 6 and miss["meta"]["skipped"] == partial["meta"]["skipped"]
    run(6, args=["find", "other"], xml=mixed)
    assert run(args=["find", "pack sample"])["results"][0]["slug"] == "sample-pack"
    simple = page.split('<p class="price">')[0] + '<p class="price">$ 45.00 incl GST</p></html>'
    assert run(html=simple)["results"] == [{"price_nzd": "45.00", "options": {}}]
    run(6, html=simple.replace('<p class="price">', '<!--<p class="price">').replace("</p>", "</p>-->"))
    run(6, html=simple.replace("</html>", "<a rel = next>Next</a></html>"))
    sale = simple.replace("$ 45.00", "$ 45.00 Original price was: $45.00. $ 30.00 Current price is: $30.00.")
    assert run(html=sale)["results"][0]["price_nzd"] == "30.00"
    assert run(html=sale)["meta"]["original_price_nzd"] == "45.00"
    run(6, html=sale.replace("30.00", "50.00"))
    run(6, html=simple.replace("$ 45.00", "<del>$ 45.00</del>"))
    description = ('<div id="tab-description"><p>Try this. Approx 1.5kg. Roast slowly.</p>'
                   '<p>Price per pack</p><p>500g each of:</p><ul><li>A &amp; B</li><li>C</li></ul></div>'
                   '<p>Other product 200g</p>')
    notes = run(html=simple.replace("</html>", description + "</html>"))["meta"]["pack_notes"]
    assert notes == ["Approx 1.5kg.", "Price per pack", "500g each of:", "A & B", "C"]
    weighed = ('<div id="tab-description"><p>Portions for your pet. Price is per kg.</p>'
               '<p>Weighed after ordering. An additional payment may be necessary.</p></div>')
    notes = run(html=simple.replace("</html>", weighed + "</html>"))["meta"]["pack_notes"]
    assert notes == ["Portions for your pet.", "Price is per kg.", "Weighed after ordering.",
                     "An additional payment may be necessary."], notes
    # Two distinct prices for the same selection cannot be settled by source order.
    conflict = page.replace("&quot;large&quot;", "&quot;small&quot;")
    run(6, html=conflict)
    run(6, xml=index.replace("/shop/</loc>", "/shop/</loc><loc>other</loc>"))
    variant = page.split('data-product_variations="[', 1)[1].split('},{', 1)[0] + '}'
    other = variant.replace("4.9000000000000004", "6")
    mixed = page.replace(variant, variant + "," + other)
    partial = run(html=mixed)
    assert partial["results"] == data["results"][1:] and partial["meta"]["skipped_count"] == 2
    for old, new in (("4.9000000000000004", "4.901"), ("true", "false"), ("250g", ""),
                     ("attribute_pa_weight", "changed")):
        partial = run(html=page.replace(old, new, 1))
        assert partial["results"] == data["results"][1:]
        assert partial["meta"]["skipped_count"] == 1 and "option 1" in partial["meta"]["skipped"][0]
    assert run(html=page.replace("4.9000000000000004", "1"))["meta"]["skipped"] == ["250g (option 1)"]
    run(6, html=page.replace("true", "false"))
    for args in (["find", "unknown"], ["price", "other"], ["find", " "], ["order", "sample-pack"]):
        run(2, args=args)
    for old, new in (("</html>", ""), ("Closed for orders", ""), ("2026", "2099"),
                     ("sample-pack", "other"), ("incl GST", "ex GST"),
                     ("&quot;:9,", "&quot;:8,"),
                     ("</html>", '<a rel="next">Next</a></html>')):
        assert old in page
        run(6, html=page.replace(old, new, 1))
    for xml in ("", index[:-20], index.replace("sample-pack", "another/pack")):
        run(6, xml=xml)
    run(4, html=cli.nzfetch.Blocked("challenge"))
    run(5, xml=cli.nzfetch.FetchError("timeout"))
    assert run(4, xml=cli.nzfetch.RateLimited("HTTP 429", retry_after="25"))["retry_after"] == "25"


assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27")
assert not cli.plain(" ’ ")

if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixtures()
    report["checks"].append("product_prices")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
