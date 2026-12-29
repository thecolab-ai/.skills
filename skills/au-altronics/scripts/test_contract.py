#!/usr/bin/env python3
"""Offline Altronics product checks."""
import json
import sys
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import ITEM, PAGE, fixture_checks, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def sale_checks():
    sale = (Path(__file__).resolve().parents[1] / "tests/fixtures/sale.html").read_text()
    prefix, _, suffix = PAGE.partition('<span class="now-price">')
    page = prefix.replace("189.00", "75.00") + sale + suffix.split("</table>")[1]
    tiers = sale[sale.index('<tr><td class="bulk-pricing-qty">2'):]
    bulk = PAGE.replace("</table>", tiers)
    with patch.object(cli, "product_page", side_effect=[page, bulk]) as fetch:
        first, second = run(ITEM), run(ITEM)
        assert [first[0], second[0]] == [0, 0], [first[0], second[0]]
        meta = first[1]["meta"]
        assert meta["each_aud"] == "75.00" and meta["was_aud"] == "89.00"
        assert meta["bulk_prices"] == [dict(quantity="2+", each_aud="75.00", was_aud="80.00"),
                                       dict(quantity="4+", each_aud="71.00")]
        assert second[1]["meta"]["each_aud"] == "189.00"
        assert second[1]["meta"]["bulk_prices"] == meta["bulk_prices"]
        fetch.side_effect = None
        css = '<style>.bulk-pricing-old {text-decoration:line-through}</style>'
        fetch.return_value = css + page
        assert run(ITEM)[1]["meta"]["bulk_prices"] == meta["bulk_prices"]
        fetch.return_value = css.replace("bulk-pricing-old", "bulk-pricing-current") + page
        assert run(ITEM)[0] == 6
        fetch.return_value = page.replace("$80.00", "unknown")
        code, partial = run(ITEM)
        assert not code and partial["meta"]["skipped"] == ["Bulk price row 2 2+"]
        assert partial["meta"]["bulk_prices"] == [dict(quantity="4+", each_aud="71.00")]
        # A broken price must not hide a second row for the same quantity.
        fetch.return_value = page.replace("$80.00", "unknown").replace("4&#x2B;", "2&#x2B;")
        assert run(ITEM)[0] == 6
        for key in ("bulk-pricing-current", "bulk-pricing-old", "then-price", "mark", "$89.00", "$75.00"):
            fetch.return_value = page.replace(key, "changed", 1)
            assert run(ITEM)[0] == 6, key


def link_checks():
    branded = PAGE.replace('"sku":', '"brand":[{"name":"Sample"}],"gtin":"0123456789012","sku":')
    with patch.object(cli, "product_page", return_value=branded) as fetch:
        for link in (cli.ROOT + "Z6302G-board/", "‘z6302G–bōard’"):
            code, doc = run(link)
            assert not code and doc["meta"]["brand"] == "Sample" and doc["meta"]["gtin"] == "0123456789012"
            fetch.assert_called_with(cli.ROOT + ITEM)
        for key, location in (("Delivery", "Delivery"), ("icon-backorder", "Virginia, QLD"),
                              ("icon-in-stock", "Auburn, NSW"), ("Auburn, NSW", "Auburn, NSW")):
            fetch.return_value = PAGE.replace(key, "changed", 1)
            code, doc = run(ITEM)
            meta = doc["meta"]
            assert not code and meta["partial"] and meta["skipped_count"] == 1
            assert meta["skipped"] == [location] and len(doc["results"]) == 11
        fetch.return_value = PAGE.replace("store-selection-item", "changed")
        assert run(ITEM)[0] == 6
        fetch.return_value = PAGE.replace("Delivery", "Auburn, NSW").replace("icon-in-stock", "unknown", 1)
        assert run(ITEM)[0] == 6


def hostile_checks():
    for final, code in ((cli.ROOT + ITEM + "/", 0), (cli.ROOT, 6), (cli.ROOT + ITEM + "?x=1", 6), (cli.ROOT + "another", 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(PAGE.encode(), "text/html", final)):
            assert run(ITEM)[0] == code
    with patch.object(cli, "product_page", return_value=PAGE) as fetch:
        for args in ([""], ["../" + ITEM], ["https://example.org/" + ITEM], [ITEM, "--page", "2"]):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        assert run("another")[0] == 6
        fetch.return_value = PAGE + '<link rel = next href="?page=2">'
        assert run(ITEM)[0] == 6
        for key in ("</html>", "Low - Call", "Z6302G",
                    "189.00", "AUD", "inc GST", "stock-location-list", "bulk-pricing-qty"):
            fetch.return_value = PAGE.replace(key, "changed", 1)
            assert run(ITEM)[0] == 6, key
        extra = ('<tr><td class="bulk-pricing-qty">2&#x2B;</td><td class="bulk-pricing-value">'
                 '<span class="bulk-pricing-current">$150.00</span></td></tr>')
        fetch.return_value = PAGE.replace("</table>", extra + "</table>")
        code, doc = run(cli.ROOT + ITEM)
        assert not code and doc["meta"]["bulk_prices"] == [dict(quantity="2+", each_aud="150.00")]
        fetch.return_value = PAGE.replace("</table>", extra * 2 + "</table>")
        assert run(ITEM)[0] == 6
        fetch.return_value = "<html>Access challenge</html>"
        assert run(ITEM)[0] == 4
        fetch.return_value = ""
        assert run(ITEM)[0] == 6
        fetch.side_effect = cli.nzfetch.FetchError("not found")
        fetch.side_effect.status = 404
        assert run(ITEM)[0] == 2
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
        code, doc = run(ITEM)
        assert code == 4 and doc["error"]["retry_after"] == "120"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run(ITEM)[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run(ITEM)[0] == 5


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        fixture_checks()
        sale_checks()
        link_checks()
        hostile_checks()
        result["checks"].extend(["stock legend", "bulk pricing", "failures"])
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
