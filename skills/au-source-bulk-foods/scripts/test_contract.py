#!/usr/bin/env python3
"""Check quantities, category matching, partial listings and errors offline."""
from contextlib import redirect_stdout, redirect_stderr
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import check_fixture


def cases():
    page = check_fixture()
    empty = page[:page.index("<li ")] + page[page.index("</ul>"):]
    for bad in (empty, empty.replace("</ul>", "Unavailable</ul>"), empty + "<a rel='next'>",
                page.replace("product type-product", "other")):
        with patch.object(cli, "fetch_text", return_value=bad):
            assert cli.request(["rice"])["error"]["code"] == 6
    with patch.object(cli, "fetch_text", return_value=page) as fetch:
        for args in (["rice", ""], ["unknown"]):
            assert cli.request(args)["error"]["code"] == 2
        fetch.assert_not_called()
        assert cli.request(["rice", "missing"])["error"]["code"] == 2
        for old, new in (("instock", "outofstock"),
                         ("</ul>", '</ul><a href="?page=2" rel = "nofollow Next">More</a>'),
                         ("</html>", ""), ("</ul>", '</ul><a rel="next">'), ("not selected", "selected"),
                         ("</li>", ""), ("<h1>Rice", "<h1>Beans")):
            fetch.return_value = page.replace(old, new)
            data = cli.request(["rice"])
            assert data["error"]["code"] == 6 and not data["results"], old
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        assert cli.request(["rice"])["error"]["retry_after"] == "60"
        fetch.side_effect = cli.nzfetch.Blocked("challenge")
        assert cli.request(["rice"])["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert cli.request(["rice"])["error"]["code"] == 5


def check_partial():
    page = check_fixture()
    with patch.object(cli, "fetch_text") as fetch:
        for old, new in (("/100g", "/100ml"), ("500g", "250g"), ("3.28", "N/A"),
                         ('<select name=', '<select disabled name='),
                         ('<option value="0.5"', '<option hidden value="0.5"'),
                         ('<a><h2', f'<a href="{cli.ROOT}product/other/" class="woocommerce-loop-product__link"><h2'),
                         ("instock", "outofstock"), ("</select>", ""), ("Arborio", "\ufffd"),
                         ("woocommerce-loop-product__title", "unknown"), ("product type-product", "other")):
            fetch.return_value = page.replace(old, new, 1)
            data = cli.request(["rice"])
            m = data["meta"]
            assert m["partial"] and m["skipped_count"] == 1 and m["total"] == 2 and m["returned"] == 1
            assert m["skipped"][0]["position"] == 1 and m["skipped"][0]["product"]
            if old in ("</select>", "woocommerce-loop-product__title"):
                assert m["skipped"][0]["reason"] == "Missing or ambiguous product details"
            assert data["results"][0]["price_aud"] == "15.95"
            assert cli.request(["rice", "arborio"])["error"]["code"] == 6
        card = page[page.index("<li "):page.index("</li>") + 5]
        fetch.return_value = page.replace(card, card * 2)
        m = cli.request(["rice"])["meta"]
        assert m["returned"] == 1 and m["skipped_count"] == 2
        assert [x["product"] for x in m["skipped"]] == ["Arborio Rice"] * 2
        for query, code in ((["rice"], 0), (["rice", "arborio"], 6)):
            out = io.StringIO()
            with redirect_stdout(out), redirect_stderr(out):
                assert cli.main(query) == code
            assert "Skipped 2" in out.getvalue() and "Arborio Rice" in out.getvalue()
        fetch.return_value = page.replace("instock", "outofstock")
        bad = cli.request(["rice"])
        assert bad["error"]["code"] == 6 and bad["meta"]["skipped_count"] == 2


def check_categories():
    page = check_fixture()
    for query, slug, label in (("Beans & Pulses", "beans-pulses", "Beans &amp; Pulses"),
                               ("Beans and Pulses", "beans-pulses", "Beans &amp; Pulses"),
                               ("Beans–Pulses", "beans-pulses", "Beans &amp; Pulses"),
                               ("Flour & Baking", "flour", "Flour &amp; Baking"),
                               ("Pāsta", "pasta", "Pasta"), ("Dried Fruit", "dried-fruit", "Dried Fruit")):
        listing = page.replace("/rice/", f"/{slug}/").replace("<h1>Rice", "<h1>" + label)
        with patch.object(cli, "fetch_text", return_value=listing) as fetch:
            data = cli.request([query, "‘Ārborio–Rice’"])
            assert data["meta"]["returned"] == 1 and data["meta"]["category"] == cli.html.unescape(label)
            assert fetch.call_args.args[0] == cli.ROOT + f"product-category/{slug}/"


# Search ignores source typography, including embedded entities.
assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke&#8217;s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


def check_redirects():
    url = cli.ROOT + "product-category/rice/"
    alternate = url[:-1] if url.endswith("/") else url + "/"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "text/html", alternate)):
        assert cli.fetch_text(url) == "page"
    for final in (url + "archive", url + "?page=2"):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "text/html", final)):
            try:
                cli.fetch_text(url)
            except ValueError as exc:
                assert "Redirect" in str(exc)
            else:
                raise AssertionError("Accepted a different listing")


if __name__ == "__main__":
    check_partial()
    check_categories()
    check_redirects()
    result = audit_skill(Path(__file__).resolve().parents[1])
    cases()
    result["checks"].append("weights_rates_and_failures")
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
