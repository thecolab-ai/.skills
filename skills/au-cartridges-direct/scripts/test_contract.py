#!/usr/bin/env python3
"""Offline cartridge lookup checks."""
import io
from contextlib import redirect_stdout
import json
import sys
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import PAGE, PRODUCT, QUERY, SEARCH, fixture_checks, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def dual_price_checks():
    captured = (Path(__file__).parents[1] / "tests/fixtures/product-dual-prices.html").read_text()
    canonical, _, _, heading, _, details = PAGE.split("\n", 5)
    page = "\n".join((canonical, heading, captured, details))
    with patch.object(cli, "fetch", return_value=page) as fetch:
        code, doc = run(*PRODUCT)
        assert code == 0 and doc["results"][0]["price_aud"] == "193.33"
        for bad in (page.replace("175.75", "193.33"), page.replace("AUD", "USD", 1),
                    page.replace("$193.33", "$192.00"),
                    page.replace("$193.33</span>", '$193.33</span>'
                                 '<span data-product-price-with-tax class="price">$175.75</span>')):
            fetch.return_value = bad
            assert run(*PRODUCT)[0] == 6


def hostile_checks():
    for args, page in [(QUERY, SEARCH), (PRODUCT, PAGE)]:
        with patch.object(cli, "fetch", return_value="<title>503 Service Unavailable</title>" + page):
            assert run(*args)[0] == 6
    with patch.object(cli, "fetch", return_value=PAGE.replace("HL-L2445DW", "HL-L2445DW’s toner")):
        assert run(*PRODUCT)[0] == 0
    for replacement in ("HL-L24’45DW", "<!--HL-L2445DW-->", "<script>var x='HL-L2445DW'</script>"):
        with patch.object(cli, "fetch", return_value=PAGE.replace("HL-L2445DW", replacement)):
            assert run(*PRODUCT)[0] == 2
    empty = (Path(__file__).parents[1] / "tests/fixtures/empty.html").read_text()
    query = ["search", "zxqv839274"]
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(empty.encode(), "text/html", cli.ROOT + "search.php")):
        assert run(*query)[0] == 6
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(
            SEARCH.encode(), "text/html", cli.ROOT + "search.php?search_query=TN2530")):
        assert run(*QUERY)[0] == 6
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(
            empty.encode(), "text/html", cli.ROOT + "search.php/?search_query=zxqv839274")):
        assert run(*query)[0] == 6
    with patch.object(cli, "fetch", return_value="<title>Service unavailable</title>" + empty):
        assert run(*query)[0] == 6
    for flags in (["--json"], []):
        args = query + flags
        with patch.object(cli, "fetch", return_value=empty), redirect_stdout(io.StringIO()) as out:
            assert cli.main(args) == 0, out.getvalue()
        assert "No products listed" in out.getvalue(), out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
    with patch.object(cli, "fetch", return_value=empty.replace("0 results", "22 results")):
        assert run(*query)[0] == 6
    for count, heading in ((2, "2 results"), (1, "1 result")):
        news = f'<h2 class="is-srOnly">News &amp; Information ({count})</h2>'
        with patch.object(cli, "fetch", return_value=news + empty.replace("0 results", heading)):
            assert run(*query)[0] == 0
    with patch.object(cli, "fetch", return_value=empty):
        assert run(*query, "--page", "2")[0] == 2
        assert run("search", "other")[0] == 6
        for field in ("page-heading", "productGrid-bulkOrderFooter-wrapper", "Products (0)"):
            with patch.object(cli, "fetch", return_value=empty.replace(field, "changed")):
                assert run(*query)[0] == 6
        for extra in ("Unavailable", "<a rel='next'></a>", "<article></article>"):
            with patch.object(cli, "fetch", return_value=empty.replace("</ul>", extra + "</ul>", 1)):
                assert run(*query)[0] == 6
    with patch.object(cli, "fetch", return_value=PAGE) as fetch:
        for args in (["product", "../login"], ["search", " "], ["search", "ink", "--page", "-1"],
                     PRODUCT[:-1] + ["invalid"]):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        assert run(*PRODUCT[:-1], "HL-L2460DW")[0] == 2
        for key in ("</html>", "data-product-sku", "AUD", "cfProductType", "$193.33", "ih__desc-"):
            fetch.return_value = PAGE.replace(key, "changed")
            assert run(*PRODUCT)[0] == 6, key
        fetch.return_value = "\n".join(line for line in PAGE.splitlines() if "cfSku" not in line)
        code, doc = run(*PRODUCT)
        assert not code and doc["results"][0]["details_sku"] is None
        assert doc["results"][0]["quick_sku"] == "TN-2530X2" and "Conflicting" not in doc["meta"]["note"]
        fetch.return_value = PAGE.replace("193.33", "36.3", 1).replace("$193.33", "$36.30").replace(
            "TN-2530X2", "different", 1).replace("cfSuitablePrinters", "missing")
        code, doc = run(*PRODUCT)
        assert not code and "Conflicting SKUs" in doc["meta"]["note"]
        assert doc["results"][0]["suitable_printers_mention"] is None and doc["results"][0]["price_aud"] == "36.30"
        for key in ("prev", "card-title", "productGrid-bulkOrderFooter", "TN2530", "2</a>"):
            fetch.return_value = SEARCH.replace(key, "changed")
            assert run(*QUERY)[0] == 6, key
        mixed = "Epson-212-Yellow-Ink-Cartridge"
        fetch.return_value = SEARCH.replace(PRODUCT[1], mixed)
        code, doc = run(*QUERY)
        assert not code and doc["results"][0]["handle"] == mixed
        assert cli.request(["product", mixed])[1] == cli.ROOT + mixed
        mixed_page = SEARCH.replace("(13)", "(14)")
        extra = '<article><h3 class="card-title"><a href="https://example.org/no">Other</a></h3></article>'
        fetch.return_value = mixed_page.replace("</li></ul>", "</li><li>" + extra + "</li></ul>", 1)
        code, doc = run(*QUERY)
        assert not code and doc["meta"]["partial"] and doc["meta"]["skipped_positions"] == [2]
        assert doc["results"][0]["handle"] == PRODUCT[1]
        assert doc["meta"]["skipped"] == [{"position": 2, "title": "Other"}]
        assert cli.request(["search", "“Ēpson 212”"])[1].endswith("search_query=Epson+212")
        assert cli.request(["search", "HL–L2445DW"])[1].endswith("search_query=HL-L2445DW")
        fetch.return_value = PAGE.replace("HL-L2445DW", "HL‑L2445DW").replace("</table>", """
            <div class="productView-info-value productView-info-value--cfManufacturer">Example</div>
            <div class="productView-info-value productView-info-value--cfCartridgeSize">Regular</div></table>""")
        item, = run(*PRODUCT[:-1], "“HL–L2445DW”")[1]["results"]
        assert item["description_mention"] and not item["suitable_printers_mention"]
        assert item["suitable_printers"] == "HL-L2350DW, HL-L2375DW"
        assert item["manufacturer"] == "Example" and item["cartridge_size"] == "Regular"
        with redirect_stdout(io.StringIO()) as out:
            assert cli.main(PRODUCT) == 0
        assert "Manufacturer | Example" in out.getvalue() and "Suitable Printers | HL-L2350DW" in out.getvalue()
        price = '<span data-product-price-with-tax class="price">$1,234.50</span>'
        for markup, expected in [(price * 2, "1234.50"), ("", None), (price + price.replace("50", "00"), None),
                                 (price.replace("price-with", "rrp-with"), None)]:
            fetch.return_value = SEARCH.replace("</article>", markup + "</article>")
            assert run(*QUERY)[1]["results"][0]["price_aud"] == expected
            with redirect_stdout(io.StringIO()) as out:
                assert cli.main(QUERY) == 0
            assert ("AUD 1234.50" if expected else "price unknown") in out.getvalue()
        fetch.return_value = SEARCH.replace("22 results", "0 results")
        assert run(*QUERY)[0] == 6
        fetch.return_value = SEARCH.replace("22 results for 'TN2530'", "22 results for 'ink'") + "results for 'TN2530'"
        assert run(*QUERY)[0] == 6
        fetch.return_value = SEARCH.replace("(13)", "(0)")
        assert run(*QUERY)[0] == 6
        fetch.return_value = ""
        assert run(*QUERY)[0] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
        code, doc = run(*QUERY)
        assert code == 4 and doc["error"]["retry_after"] == "120"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run(*QUERY)[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run(*QUERY)[0] == 5


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        fixture_checks()
        dual_price_checks()
        hostile_checks()
        result["checks"].extend(["prices", "model mentions", "paging", "failures"])
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
