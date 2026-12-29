#!/usr/bin/env python3
"""Offline Barbeques Galore Australia checks."""
import io
import json
from contextlib import redirect_stdout
import sys
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import ITEM, PAGE, fixture_checks, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def spec_checks():
    with patch.object(cli, "fetch_text", return_value=PAGE) as fetch:
        for link in (cli.ROOT + ITEM + "/", ITEM.upper(), ITEM.replace("ziggy-", "“zīggy–") + "”"):
            assert run(link)[0] == 0
            assert fetch.call_args.args[0] == cli.ROOT + ITEM
        for bad in (ITEM + "?variant=12", ITEM + "//", cli.ROOT + "../" + ITEM):
            assert run(bad)[0] == 2

        extra = ("<dt>Natural gas conversion</dt><dd>Kit separate</dd>"
                 "<dt>Dishwasher–safe cooking grills</dt><dd>Yes</dd>"
                 "<dt>Warranty</dt><dd>1 year</dd>")
        fetch.return_value = PAGE.replace("<dt>Cart", extra + "<dt>Cart")
        code, doc = run(ITEM)
        assert not code and [r["value"] for r in doc["results"][-4:-1]] == ["Kit separate", "Yes", "1 year"]

        kit = PAGE.replace("<dt>Fuel", "<dt>Kit</dt><dd>Cart set</dd><dt>Fuel")
        kit = kit.replace("<h3>DIMENSIONS</h3>", "<h3>WHAT IS INCLUDED</h3>")
        kit = kit.replace("<dt>Height, hood closed</dt><dd>462 mm</dd>",
                          "<dt>Barbecue</dt><dd>B</dd><dt>Cart</dt><dd>C</dd>")
        kit = kit.replace("Height, hood open", "Shipping").replace("813 mm", "2 cartons")
        kit = kit.replace("<dt>Cart</dt><dd>Sold separately", "<dt>Kit contents</dt><dd>B + C")
        fetch.return_value = kit
        code, doc = run(ITEM)
        assert not code and "Assembled dimensions unknown" in doc["meta"]["note"]
        assert [r["value"] for r in doc["results"][-4:]] == ["B", "C", "2 cartons", "B + C"]
        fetch.return_value = kit.replace("Shipping", "Other")
        assert run(ITEM)[0] == 6
        duplicate = '<div class="bbq-pdp-spec-group"><h3>WHAT IS INCLUDED</h3><dl><dt>Cart</dt><dd>Excluded</dd></dl></div>'
        fetch.return_value = kit.replace("</html>", duplicate + "</html>")
        assert run(ITEM)[0] == 6
        fetch.return_value = PAGE.replace("<dt>Fuel", "<dt>SKU</dt><dd>OTHER</dd><dt>Fuel")
        assert run(ITEM)[0] == 6
        fetch.return_value = PAGE.replace("option selected", 'option data-selected="false"')
        assert run(ITEM)[0] == 6
        fetch.return_value = PAGE.replace("W 1174 × D 579 × H 462", "")
        code, doc = run(ITEM)
        assert not code and doc["meta"]["skipped_count"] == 1
        assert all(r["value"] != "See dimensions" for r in doc["results"])

        fetch.return_value = PAGE.replace("Fuel", "").replace("813 mm", "")
        code, doc = run(ITEM)
        assert not code and len(doc["results"]) == 3 and doc["meta"]["partial"]
        assert doc["meta"]["skipped_count"] == 2
        assert [r["name"] for r in doc["meta"]["skipped"]] == ["Row 2", "Height, hood open"]
        with redirect_stdout(io.StringIO()) as out:
            assert cli.main([ITEM]) == 0
        assert "2 skipped" in out.getvalue() and "Skipped DIMENSIONS Height, hood open" in out.getvalue()
        fetch.return_value = PAGE.replace("Cart</dt>", "Cart</dt><dd>Yes</dd><dt>Cārt</dt>")
        assert run(ITEM)[1]["meta"]["skipped_count"] == 2
        fetch.return_value = PAGE.replace("<dd>ZGTGC</dd>", "<dd></dd>")
        assert run(ITEM)[0] == 6


def hostile_checks():
    url = cli.ROOT + ITEM
    for final, code in ((url + "/", 0), (cli.ROOT, 6), (url + "?variant=other", 6)):
        page = PAGE.replace(url + '"', url + '/"')
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "", final)):
            assert run(ITEM)[0] == code
    with patch.object(cli, "fetch_text", return_value=PAGE) as fetch:
        for args in ([""], ["../" + ITEM], ["https://example.org/" + ITEM], [ITEM, "--page", "2"]):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        assert run("another")[0] == 6
        canonical = f'<link rel="canonical" href="{url}">'
        fetch.return_value = PAGE.replace(canonical, f'<!--{canonical}-->')
        assert run(ITEM)[0] == 6
        for key in ("</html>", "DIMENSIONS", "data-sku", "ZGTGC", "Product ID", "$499.00",
                    "$599.00", "selected", "</dd>", "data-sticky-price"):
            fetch.return_value = PAGE.replace(key, "", 1)
            assert run(ITEM)[0] == 6, key
        fetch.return_value = PAGE.replace(
            '<dt>Size (mm)</dt><dd>W 1174 × D 579 × H 462 <a>See dimensions</a></dd>',
            '<dt>Burners</dt><dd>2 (Twin Grill)</dd>')
        code, doc = run(ITEM)
        assert not code and doc["results"][0]["label"] == "Burners"
        assert [row["value"] for row in doc["results"] if row["group"] == "DIMENSIONS"] == ["462 mm", "813 mm"]
        fetch.return_value = fetch.return_value.replace("DIMENSIONS", "OTHER")
        assert run(ITEM)[0] == 6
        fetch.return_value = PAGE.replace("<dt>Fuel</dt><dd>LPG</dd>", "")
        assert run(ITEM)[0] == 0
        for heading in ("Dimensions", "DIMENSIONS & COOKING AREA", "Dimensions & Cooking Area"):
            fetch.return_value = PAGE.replace("DIMENSIONS", heading.replace("&", "&amp;"))
            code, doc = run(ITEM)
            assert not code and doc["results"][0]["label"] == "Size (mm)"
            assert [r["value"] for r in doc["results"] if r["group"] == heading] == ["462 mm", "813 mm"]
        fetch.return_value = PAGE.replace("<h3>MODEL</h3>", "<h3>Dimensions</h3>")
        assert run(ITEM)[0] == 6
        fetch.return_value = PAGE.replace("$599.00", "").replace("data-variant-compare>", "data-variant-compare hidden>")
        code, doc = run(cli.ROOT + ITEM)
        assert not code and doc["meta"]["compare_at_aud"] is None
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
        hostile_checks()
        spec_checks()
        result["checks"].extend(["SKU, prices and dimensions", "failures"])
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
