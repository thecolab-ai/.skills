#!/usr/bin/env python3
"""Exercise the initial SKU, crossed-out price and secondary offer checks."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import BASE, fixture, page
from contract_test import run_contract_test


def check():
    fixture()
    source = page()

    def invoke(code, body=source, product=BASE, final=BASE + "?country=NZ"):
        output = io.StringIO()
        reply = (body.encode(), "text/html", final) if isinstance(body, str) else body
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]) as fetch, redirect_stdout(output):
            assert cli.main([product, "--json"]) == code, output.getvalue()
        data = json.loads(output.getvalue())
        assert data["meta"]["retrieved_at"].endswith("Z")
        if code:
            assert data["error"]["code"] == code and data["results"] == []
        else:
            assert fetch.call_args.args[0] == data["meta"]["source_url"] == BASE + "?country=NZ"
        if code == 2 and isinstance(body, str):
            fetch.assert_not_called()
        return data

    invoke(6, source.replace("</html>", '<a rel="alternate Ne&#120;t" href="?start=20">More</a>' + "</html>"))
    invoke(0, source.replace("</html>", '<a data-rel="next" rel="next-week">Calendar</a>' + "</html>"))
    invoke(0, final=BASE + "/?country=NZ")
    for final in (BASE, BASE + "?country=AU", BASE + "-other?country=NZ", BASE + "?country=NZ&variant=1"):
        invoke(6, final=final)
    assert not invoke(0, product="example")["meta"]["partial"]
    assert invoke(0, product=BASE + "?country=NZ")["results"][0]["prices_differ"]
    for bad in ("", " ", "https://example.com/products/test", BASE + "?variant=1", "../example"):
        invoke(2, product=bad)
    for old, new in (("NZD", "AUD"), ("3840", "3900"), ("$38.40", "$40.00"), ("</html>", ""),
                     ("Test &amp;", "Other"), ("<s ", "<span "), ("canonical", "next"),
                     ("20032239", ""), ("data-price", "old-price"), ("price__sale", "expired")):
        invoke(6, source.replace(old, new, 1))
    invoke(6, source.replace("$38.40", "$37.40", 1).replace("3840", "3740", 1))
    bad = source.replace('"sku": "20032239"', '"sku": "other"')
    for body in (bad, source.replace('"price":', "malformed")):
        partial = invoke(0, body)
        assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
        assert partial["results"][0]["displayed_nzd"] == "38.40"
        assert partial["results"][0]["prices_differ"] is None
    gtin = source.replace('"price":', '"gtin12": 012345678901, "price":')
    assert invoke(0, gtin)["results"][0]["structured_nzd"] == "47.99"
    missing = cli.nzfetch.UnexpectedReply("HTTP 404")
    observed = json.loads((Path(__file__).parents[1] / "tests/fixtures/missing-product.json").read_text())
    missing.status = observed["status"]
    invoke(6, missing)
    for fragment in ('<a rel="next">More</a>', '<title>Service unavailable</title>'):
        body = observed["body"].replace("</html>", fragment + "</html>")
        missing.__cause__ = cli.HTTPError(observed["url"], 404, "Not Found", {}, io.BytesIO(body.encode()))
        invoke(6, missing, product=observed["url"])
    for body, product, code in ((observed["body"], BASE, 6), ("", observed["url"], 6),
                                (source, observed["url"], 6), (observed["body"], observed["url"], 2)):
        missing.__cause__ = cli.HTTPError(observed["url"], missing.status, "Not Found", {}, io.BytesIO(body.encode()))
        error = invoke(code, missing, product=product)["error"]
    assert error["type"] == "invalid_input" and error["message"] == "Product not found. Check the handle."
    after_limit = cli.nzfetch.FetchError("HTTP 404")
    after_limit.status = 404
    after_limit.retry_after = "30"
    for error, code in ((after_limit, 5), (cli.nzfetch.UnexpectedReply("bad page"), 6),
                        (cli.nzfetch.FetchError("down"), 5),
                        (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.RateLimited("429", retry_after="9"), 4)):
        assert invoke(code, error)["error"].get("retry_after") == error.retry_after


if __name__ == "__main__":
    check()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
