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
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[page, bulk]) as fetch:
        first, second = run(ITEM), run(ITEM)
        assert [first[0], second[0]] == [0, 0], [first[0], second[0]]
        meta = first[1]["meta"]
        assert meta["each_aud"] == "75.00" and meta["was_aud"] == "89.00"
        assert meta["bulk_prices"] == [dict(quantity="2+", each_aud="75.00", was_aud="80.00"),
                                       dict(quantity="4+", each_aud="71.00")]
        assert second[1]["meta"]["each_aud"] == "189.00"
        assert second[1]["meta"]["bulk_prices"] == meta["bulk_prices"]
        fetch.side_effect = None
        for key in ("bulk-pricing-current", "bulk-pricing-old", "then-price", "mark", "$89.00", "$75.00"):
            fetch.return_value = page.replace(key, "changed", 1)
            assert run(ITEM)[0] == 6, key


def hostile_checks():
    with patch.object(cli.nzfetch, "fetch_text", return_value=PAGE) as fetch:
        for args in ([""], ["../" + ITEM], ["https://example.org/" + ITEM], [ITEM, "--page", "2"]):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        assert run("another")[0] == 6
        for key in ("</html>", "Low - Call", "Delivery", "icon-backorder", "icon-in-stock", "Z6302G",
                    "189.00", "AUD", "inc GST", "Auburn, NSW", "stock-location-list", "bulk-pricing-qty"):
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
        hostile_checks()
        result["checks"].extend(["stock legend", "bulk pricing", "failures"])
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
