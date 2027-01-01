#!/usr/bin/env python3
"""Offline Bear & Moo CLI checks."""
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import datetime, timezone
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import sample, fixture
from contract_test import run_contract_test


def check():
    fixture()
    html = ('<link rel="canonical" href="https://bearandmoo.co.nz/collections/cloth-nappies">'
            '<script>Shopify.currency = {"active":"NZD","rate":"1.0"};</script>'
            '<label><input name="filter.p.vendor" value="Bear &amp; Moo">'
            "<span class='ml-1 filter-products-count'>(2)</span></label></html>")
    first = sample()[0]
    for v in first["variants"]:
        v["updated_at"] = datetime.now(timezone.utc).isoformat()
    second = dict(first, id=1, title="TEST BUNDLE", handle="sample", options=[],
                  variants=[dict(first["variants"][0], product_id=1, id=12,
                                 title="Default Title", price="0.00", sku=None)])

    def invoke(code, *args, page=html, batches=None):
        output = io.StringIO()
        if batches is None:
            batches = [{"products": [first]}, {"products": [second]}]
        replies = iter(batches)

        def response(url, **kwargs):
            if "products.json" not in url:
                return page.encode(), "text/html", url
            batch = next(replies)
            if isinstance(batch, Exception):
                raise batch
            return json.dumps(batch).encode(), "application/json", url

        with patch.object(cli, "PAGE_SIZE", 1), patch.object(cli.nzfetch, "fetch_bytes", side_effect=response) as fetch, \
                redirect_stdout(output):
            assert cli.main(["nappies", *args, "--json"]) == code, output.getvalue()
        data = json.loads(output.getvalue())
        assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"]
        if code:
            assert data["error"]["code"] == code and data["results"] == []
        else:
            last = 2 if data["results"] else 1
            assert fetch.call_args.args[0].endswith(f"country=NZ&limit=1&page={last}")
        return data

    empty = html.replace("(2)", "(0)")
    feed = {"products": []}
    doc = invoke(0, "--query", "cotton", page=empty, batches=[feed])
    assert not doc["results"] and "No products listed" in doc["meta"]["warning"]
    with patch.object(cli, "fetch", side_effect=[empty, json.dumps(feed)]), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["nappies"]) == 0 and "No products listed" in out.getvalue()
    for marker in ("<a rel='next'>Next</a>", '<a href="?page=2">2</a>', "Unable to load",
                   '<a href="/products/test">Test</a>'):
        invoke(6, page=empty.replace("</html>", marker + "</html>"), batches=[feed])
    invoke(6, page=empty.replace("filter.p.vendor", "other"), batches=[feed])
    invoke(6, page=empty, batches=[{"products": [first]}])
    invoke(6, page=empty, batches=[dict(feed, next="page2")])
    invoke(6, batches=[{"products": [first], "next": "page2"}])
    url = cli.SHOP + "/collections/cloth-nappies/products.json?country=NZ&limit=1&page=2"
    for final in (url.split("?")[0], url.replace("page=2", "page=1"), url.replace("country=NZ&", "")):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b'{"products":[]}', "application/json", final)):
            try:
                cli.fetch(url, feed=True)
            except ValueError as exc:
                assert "Redirect" in str(exc)
            else:
                raise AssertionError("Lost collection parameters")
    final = url.replace("country=NZ&limit=1", "limit=1&country=NZ")
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"{}", "application/json", final)):
        assert cli.fetch(url, feed=True) == "{}"
    invoke(6, page=empty)
    # A vendor input outside the parsed labels must not silently shorten the collection.
    incomplete = html.replace("</html>", '<input name="filter.p.vendor" value="Other"></html>')
    invoke(6, page=incomplete)
    invoke(6, page=empty.replace("</html>", "<a rel='next'></a></html>"), batches=[{"products": []}])
    all_rows = invoke(0)
    assert all_rows["meta"]["verified_options"] == 3 and not all_rows["meta"]["partial"]
    assert all_rows["results"][-1]["price_nzd"] is None
    assert invoke(0, "--query", "bamboo CH786-B")["results"][0]["available_online"] is False
    for query in ("CH786 – Bamboo", "CH786 - Turtles Bamboo", "CH786 — Bāmbōo"):
        match, = invoke(0, "--query", query)["results"]
        assert match["sku"] == "BMO-CNOS-CH786-B"
    swim = deepcopy(second)
    swim["variants"][0]["sku"] = "BMO-CNSW-CH786"
    for query in ("CH786-", "CH786–"):
        matches = invoke(0, "--query", query, batches=[{"products": [first]}, {"products": [swim]}])
        assert [r["option"] for r in matches["results"]] == ["Suede Cloth", "Bamboo"]
    for query in ("CH786–B", "“BMO‑CNOS‑CH786‑B”", "Bāmbōo CH786—B", "CH786 – B", "Bamboo – CH786–B"):
        match, = invoke(0, "--query", query)["results"]
        assert match["sku"] == "BMO-CNOS-CH786-B" and not match["available_online"]
    priced = deepcopy(first)
    priced["variants"][0]["compare_at_price"] = "23.50"
    priced["variants"][1]["compare_at_price"] = "bad"
    prices = invoke(0, batches=[{"products": [priced]}, {"products": [second]}])["results"]
    assert [r["compare_at_price_nzd"] for r in prices] == ["23.50", None, None]
    assert prices[0]["price_nzd"] == "18.95"
    with patch.object(cli, "catalogue", return_value=([priced], {priced["vendor"]})), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["nappies"]) == 0
    assert "NZD 18.95 (compare at NZD 23.50)" in out.getvalue()
    odd = dict(second, vendor="Unknown")
    partial = invoke(0, batches=[{"products": [first]}, {"products": [odd]}])
    assert partial["meta"]["skipped_count"] == 1 and "ID 1" in partial["meta"]["skipped"][0]
    assert partial["meta"]["returned"] == 2
    assert invoke(0, "--query", "test bundle")["results"][0]["option"] is None
    invoke(2, "--query", "no-match")
    invoke(2, "--query", "")
    invoke(2, "--page", "2")
    for changed in (html[:-8], html.replace("filter-products-count", "Count"), html.replace("NZD", "USD")):
        invoke(6, page=changed)
    for batch in ([], [first], None):
        invoke(6, batches=[{"products": [first]}, {"products": batch}])
    collision = deepcopy(second)
    collision["variants"][0]["id"] = first["variants"][0]["id"]
    pages = [{"products": [first]}, {"products": [collision]}]
    partial = invoke(0, batches=pages)
    assert [r["option"] for r in partial["results"]] == ["Bamboo"]
    assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 2
    for pos, reason in enumerate(partial["meta"]["skipped"], 1):
        assert f"product {pos} " in reason and "variant ID 47350498918489" in reason
    invoke(6, "--query", "test bundle", batches=pages)
    broken = deepcopy(first)
    broken["variants"].pop()
    assert invoke(0, batches=[{"products": [broken]}, {"products": [second]}])["meta"]["partial"]
    invoke(6, page=html.replace("Bear &amp; Moo", "Different"))
    old = deepcopy(first)
    old["variants"][0]["updated_at"] = "2000-01-01T00:00:00Z"
    result = invoke(0, "--query", "Suéde CH786-S", batches=[{"products": [old]}, {"products": [second]}])
    assert result["meta"]["latest_data"] is None and result["results"][0]["updated_at"] is None
    assert "over two days" in result["meta"]["warning"]
    for key, value in (("price", "$4"), ("updated_at", "2999-01-01T00:00:00Z"),
                       ("product_id", 9), ("available", "false")):
        broken = deepcopy(first)
        broken["variants"][0][key] = value
        pages = [{"products": [broken]}, {"products": [second]}]
        partial = invoke(0, batches=pages)
        assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
        assert partial["meta"]["returned"] == 2
        invoke(6, "--query", "CH786-S", batches=pages)
    for exc, code in ((cli.nzfetch.FetchError("down"), 5), (cli.nzfetch.Blocked("403"), 4),
                      (cli.nzfetch.RateLimited("429", retry_after="7"), 4)):
        assert invoke(code, batches=[exc])["error"].get("retry_after") == exc.retry_after


if __name__ == "__main__":
    import cli
    assert cli.plain("Hawke’s  Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    check()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
