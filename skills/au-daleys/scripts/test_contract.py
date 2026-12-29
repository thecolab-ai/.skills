#!/usr/bin/env python3
"""Offline Daleys listing checks."""
import contextlib
import io
import json
import sys
from datetime import date
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import BANANA, PAGE, fixture_checks, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def hostile_checks():
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(PAGE.encode(), "", cli.ROOT)):
        assert run(BANANA)[0] == 6
    with patch.object(cli, "fetch_page", return_value=PAGE) as fetch, patch.object(cli, "datetime") as clock:
        clock.now.return_value.date.return_value = date(2026, 12, 23)
        for args in (["../x.htm"], ["a.htm?test"], ["x"], [BANANA, "--page", "2"]):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        assert run("another.htm")[0] == 6
        for key in ("</html>", "Height", "AUD", "priceValidUntil", "<td>5675</td>",
                    "valueAvailable", "Propagation"):
            fetch.return_value = PAGE.replace(key, "")
            assert run(BANANA)[0] == 6, key
        for key in ("Sold Out", "$49.00", "In Stock(51)"):
            fetch.return_value = PAGE.replace(key, "")
            code, doc = run(BANANA)
            assert not code and doc["meta"]["partial"]
            assert doc["meta"]["skipped_count"] == (2 if "51" in key else 1)
        for original, change in (("In Stock(51)", "Unknown"),
                                 (">Buy 2+ @$24.00ea", ">"),
                                 (">Buy 2+", ">Buy 3+"),
                                 (">Buy 2+ @$24.00ea", ">Buy 2+ @$23.00ea"),
                                 ('"minValue":2', '"minValue":3'),
                                 ('"minValue":2', '"minValue":null'),
                                 (">Buy 2+ @$24.00ea", "><del>Buy 2+ @$24.00ea</del>"),
                                 ("<span>Buy 2+ @$24.00ea</span> <span> usually:$29.00ea</span>", ""),
                                 ("$<span>24.00</span>", "<s>$24.00</s>"),
                                 ("<td><span>Buy", '<td style="text-decoration:line-through"><span>Buy')):
            fetch.return_value = PAGE.replace(original, change, 1)
            code, doc = run(BANANA)
            assert not code and doc["meta"]["total_offers"] == 3 and doc["meta"]["partial"]
            assert doc["meta"]["skipped_offers"] == [{"column": 1, "sku": "5269"}]
            assert [row["price_aud"] for row in doc["results"]] == ["29.00", "49.00"]
        height = ('<b>Max Height (when in the ground with good conditions)</b> '
                  '<span class="daley-product-specifications-values">2-3m</span>')
        fetch.return_value = PAGE.replace("</html>", height + "</html>")
        code, doc = run(BANANA)
        assert not code and doc["meta"]["max_height_in_ground"] == "2-3m"
        assert doc["results"][0]["height"] == "20-30cm"
        with contextlib.redirect_stdout(io.StringIO()) as out:
            assert cli.main([BANANA]) == 0
        assert "Max height in the ground with good conditions: 2-3m" in out.getvalue()
        fetch.return_value = PAGE.replace("</html>", height * 2 + "</html>")
        assert run(BANANA)[1]["meta"]["max_height_in_ground"] is None
        offer_start = PAGE.index('{"@type":"Offer"')
        second_start = PAGE.index('{"@type":"Offer"', offer_start + 1)
        for broken in (PAGE.replace('"sku":"5269",', "", 1),
                       PAGE.replace('"sku":"5269"', '"sku":"unexpected"', 1),
                       PAGE[:offer_start] + 'null,' + PAGE[second_start:]):
            fetch.return_value = broken
            code, doc = run(BANANA)
            assert not code and doc["meta"]["skipped_offers"] == [{"column": 1, "sku": "5269"}]
            assert [r["price_aud"] for r in doc["results"]] == ["29.00", "49.00"]
        fetch.return_value = PAGE.replace('"sku":"5269"', '"sku":"5675"', 1)
        assert run(BANANA)[0] == 6
        # With both discount indicators gone, a damaged sibling SKU cannot
        # establish which of two prices is the unrestricted single.
        ambiguous = PAGE.replace('"eligibleQuantity"', '"unknown"', 1).replace(
            "<span>Buy 2+ @$24.00ea</span> <span> usually:$29.00ea</span>", "")
        fetch.return_value = ambiguous.replace(
            '"sku":"5269","priceCurrency":"AUD","price":"29.00"', '"priceCurrency":"AUD","price":"29.00"')
        code, doc = run(BANANA)
        assert not code and [r["price_aud"] for r in doc["results"]] == ["49.00"]
        fetch.return_value = PAGE.replace("</html>", "<!--" + height + "--></html>")
        assert run(BANANA)[1]["meta"]["max_height_in_ground"] is None
        fetch.return_value = PAGE.replace("<td>4L</td>", "<td> </td>")
        code, doc = run(BANANA)
        assert not code and [r["pot_volume"] for r in doc["results"]] == ["0.75L", "0.75L", None]
        assert doc["results"][2]["height"] == "50-60cm" and doc["results"][2]["availability"] == "Sold Out"
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            assert cli.main([BANANA]) == 0
        assert "pot size unknown" in out.getvalue()
        fetch.return_value = PAGE.replace("<td>4L</td>", "")
        assert run(BANANA)[0] == 6
        tea = (Path(__file__).resolve().parents[1] / "tests/fixtures/tea.html").read_text()
        fetch.return_value = tea
        code, doc = run("tea-plant-australia.htm")
        assert not code and doc["meta"]["total_offers"] == 3
        first, second, third = doc["results"]
        assert first["sku"] == "1114" and first["availability"] == "Pre Order 1-6 months"
        assert first["price_aud"] == "19.90" and first["special"] == "Pre Order Options"
        assert second["availability"] == third["availability"] == "Sold Out"
        assert [second["pot_volume"], third["pot_volume"]] == ["0.25L", "0.33L"]
        for bad in (tea.replace("PreOrder", "InStock"), tea.replace("Pre Order<br>1-6 months", "Sold Out"),
                    tea.replace('"valueAvailable": 0', '"valueAvailable": 127', 1)):
            fetch.return_value = bad
            code, doc = run("tea-plant-australia.htm")
            assert not code and doc["meta"]["skipped_offers"] == [{"column": 1, "sku": "1114"}]
            assert doc["results"] == [second, third]
        fetch.return_value = ""
        assert run(BANANA)[0] == 6
        fetch.side_effect = cli.nzfetch.FetchError("unknown")
        fetch.side_effect.status = 404
        assert run(BANANA)[0] == 2
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
        code, doc = run(BANANA)
        assert code == 4 and doc["error"]["retry_after"] == "120"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run(BANANA)[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run(BANANA)[0] == 5


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        fixture_checks()
        hostile_checks()
        result["checks"].extend(["prices", "pot sizes", "failures"])
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
