#!/usr/bin/env python3
"""Deterministic unit and filter checks."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SEARCH, PRODUCT, check_fixture


def run(args, code, page=SEARCH):
    output = StringIO()
    with patch.object(cli, "read_source", side_effect=[page]), redirect_stdout(output):
        assert cli.main([*args, "--json"]) == code
    result = json.loads(output.getvalue())
    assert result["meta"]["source_url"].startswith(cli.BASE)
    assert result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["results"] == [] and result["error"]["code"] == code
    return result


def check_cli():
    check_fixture()
    search = ["search", "wire"]
    item = ["product", "12-wire"]
    assert run(search, 0)["meta"]["paging_complete"]
    second = SEARCH.replace("2 products", "26 products") + '<span aria-current="page">2</span>'
    assert run(search + ["--page", "2"], 0, second)["meta"]["next_page"] is None
    run(search, 6, second)
    empty = "<h1>Results for ‘wire’ (0 products)</h1>No results found for ‘wire’ Prices include GST</html>"
    run(search, 6, empty)
    capped = empty.replace("0 products", "1132 products")
    for number in ("43", "48"):
        result = run(search + ["--page", number], 2, capped)
        assert result["meta"]["total"] == 1132 and result["meta"]["partial"]
        assert not result["meta"]["paging_complete"]
        assert "1132" in result["error"]["message"] and "incomplete" in result["error"]["message"]
    run(search, 6, capped.replace("No results found for", ""))

    for args in (["search", ""], ["product", "../wrong"], search + ["--page", "0"]):
        run(args, 2)
    run(["search", "other"], 6)
    partial = run(search, 0, SEARCH.replace("font-mono", "other", 1))
    assert partial["meta"]["skipped"] == ["card 1 12-wire"] and partial["meta"]["returned"] == 1
    assert run(item, 0, PRODUCT)["results"][0]["store_stock"]["Albany"] == "Out of Stock"
    regular = '<span class="text-lg text-gray-400 line-through">$14.50</span>'
    sale = PRODUCT.replace("$14.50", "$13.50").replace("</span>", "</span>" + regular, 1)
    prices = run(item, 0, sale)["results"][0]["volume_prices"]
    assert prices[0] == {"buy_from": 1, "price_nzd_incl_gst": "13.50"}
    for old, new in ((regular, ""), ("line-through", "text-gray-500"), ("$14.50", "$15.00"),
                     ("$13.50", "$13.25"), ("font-black", "hidden"), ("font-black", "line-through")):
        run(item, 6, sale.replace(old, new, 1))
    run(item, 6, PRODUCT.replace("$14.50", "$14.00", 1))
    price_start = PRODUCT.rindex('<div class="flex items-center justify-between text-sm')
    price_end = PRODUCT.index("</div>", price_start) + len("</div>")
    for left, right in (("<template>", "</template>"), ("<script>", "</script>"),
                        ("<div hidden>", "</div>"), ("<!--", "-->")):
        for part in ("$13.05", PRODUCT[price_start:price_end]):
            page = PRODUCT.replace(part, left + part + right)
            result = run(item, 0, page)
            assert result["meta"]["partial"] and result["meta"]["skipped"] == ["price row 2"]
            assert result["results"][0]["volume_prices"] == [{"buy_from": 1, "price_nzd_incl_gst": "14.50"}]
    start = PRODUCT.index('<div><span class="text-gray-500">Henderson')
    end = PRODUCT.index("</div>", start) + len("</div>")
    for left, right in (("<!--", "-->"), ("<template>", "</template>"), ("<del>", "</del>"),
                        ("<div hidden>", "</div>"), ("<script>", "</script>")):
        hidden = PRODUCT[:start] + left + PRODUCT[start:end] + right + PRODUCT[end:]
        result = run(item, 0, hidden)
        assert result["meta"]["partial"] and result["meta"]["skipped"] == ["Henderson"]
        assert result["results"][0]["store_stock"] == {"Albany": "Out of Stock", "Henderson": None}
        assert len(result["results"][0]["volume_prices"]) == 2
    for tag in ('<div hidden>', '<div class="hidden">', '<div style="display: none">'):
        hidden = PRODUCT.replace('<div><span class="text-gray-500">Henderson', tag + '<span class="text-gray-500">Henderson')
        result = run(item, 0, hidden)
        assert result["meta"]["partial"] and result["meta"]["skipped"] == ["Henderson"]
        assert result["results"][0]["store_stock"] == {"Albany": "Out of Stock", "Henderson": None}
        assert len(result["results"][0]["volume_prices"]) == 2
    for old, new in (("NZD", "AUD"), ("14.50", "14.00"), ("</html>", ""), ("12-wire", "13-wire"),
                     ("Prices include GST", ""), ("Buy 1+", "Buy 20+"), ("14.50", "0.00")):
        run(item, 6, PRODUCT.replace(old, new, 1))
    bad = PRODUCT.replace("$13.05", "<s>$13.05</s>").replace("Albany", "Unknown")
    d = run(item, 0, bad)
    assert d["meta"]["skipped"] == ["price row 2", "Albany"] and d["meta"]["partial"]
    assert len(d["results"][0]["volume_prices"]) == 1 and d["results"][0]["store_stock"]["Albany"] is None
    out = StringIO()
    with patch.object(cli, "read_source", return_value=bad), redirect_stdout(out):
        assert cli.main(item) == 0
    assert "Partial. Skipped 2 price row 2 Albany" in out.getvalue()
    run(search, 6, "")
    run(search, 5, cli.nzfetch.FetchError("timeout"))
    run(search, 4, cli.nzfetch.Blocked("blocked"))
    missing = cli.nzfetch.UnexpectedReply("HTTP 404")
    missing.status = 404
    error = run(item, 2, missing)["error"]
    assert error["type"] == "invalid_input" and error["message"] == "Product not found"
    run(search, 5, missing)
    after_wait = cli.nzfetch.FetchError("HTTP 404")
    after_wait.status = 404
    after_wait.asked_to_wait = True
    run(item, 5, after_wait)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run(search, 4, limited)["error"]["retry_after"] == "60"


def check_listing_prices():
    term = "“W–01”"
    args = ["search", term]
    page = SEARCH.replace("wire&rsquo;", term + "&rsquo;")
    first, other = run(args, 0, page)["results"]
    assert first["sku_matches_query"] and not other["sku_matches_query"]
    assert first["price_nzd_incl_gst"] == "14.50" and first["regular_price_nzd_incl_gst"] == "18.00"
    assert other["price_nzd_incl_gst"] == "1200.00" and other["regular_price_nzd_incl_gst"] is None
    accented = SEARCH.replace("wire&rsquo;", "LĀ01&rsquo;").replace("W 01", "LA01")
    assert run(["search", "LĀ01"], 0, accented)["results"][0]["sku_matches_query"]
    run(["search", "LA01"], 6, accented)  # Keep the upstream echo check strict.
    for old, new in (("$14.50", "$0.00"), ("$14.50", "$1,4.50"), ("$18.00", "$12.00"),
                     ("line-through", "no-strike"), ("font-bold", "hidden font-bold"),
                     ("$14.50", "<s>$14.50</s>"), ("$14.50", "$14.50 $4.00")):
        result = run(args, 0, page.replace(old, new, 1))
        a, b = result["results"]
        assert a["price_nzd_incl_gst"] is None and a["regular_price_nzd_incl_gst"] is None
        assert a["handle"] == "12-wire" and b == other
        assert result["meta"]["partial"] and result["meta"]["skipped"] == ["card 1 12-wire price"]
    out = StringIO()
    with patch.object(cli, "read_source", return_value=page), redirect_stdout(out):
        assert cli.main(args) == 0
    assert "NZD 14.50 incl GST" in out.getvalue() and "regular NZD 18.00" in out.getvalue()
    assert out.getvalue().count("SKU matches") == 1


def check_compact_sku():
    page = SEARCH.replace("wire&rsquo;", "W01&rsquo;")
    a, b = run(["search", "W01"], 0, page)["results"]
    assert a["sku"] == "W 01" and a["sku_matches_query"] and not b["sku_matches_query"]
    assert not run(["search", "W01"], 0, page.replace("W 01", "W.01"))["results"][0]["sku_matches_query"]


def check_inactive_cards():
    args = ["search", "wire"]
    second = run(args, 0)["results"][1]
    media = '<div class="overflow-hidden"><img aria-hidden="true" alt="Hidden cable"></div>'
    assert run(args, 0, SEARCH.replace("Audio wire", media + "Audio wire"))["results"] == run(args, 0)["results"]
    for old, new in (('<div class="card-lift"', '<div hidden class="card-lift"'),
                     ("font-mono", "hidden font-mono"), ("W 01", "<del>W 01</del>"),
                     ("W 01", "W <span hidden>01</span>"), ("font-mono", "line-through font-mono")):
        doc = run(args, 0, SEARCH.replace(old, new, 1))
        assert doc["results"] == [second]
        assert doc["meta"]["partial"] and doc["meta"]["skipped"][0].startswith("card 1")


def check_empty():
    import io
    empty = (Path(__file__).resolve().parents[1] / "tests/fixtures/empty.html").read_text()
    search = ["search", "zzqxwkplm"]
    for flags in (["--json"], []):
        args = search + flags
        out = io.StringIO()
        with (patch.object(cli, "read_source", side_effect=[empty]),
              redirect_stdout(out)):
            assert cli.main(args) == 0, out.getvalue()
        text = out.getvalue()
        if flags:
            data = json.loads(text)
            assert data["results"] == [] and data["meta"]["source_url"]
        assert "No products listed" in text
    for bad in (empty.replace("0 products", "2 products"), empty.replace("No results found", "Offline"),
                empty.replace("</main>", "<a rel='next'>more</a></main>"),
                empty.replace("</html>", "<link rel='next'></html>"),
                empty.replace("</html>", "<link rel='prev' href='?page=1'></html>")):
        run(search, 6, bad)
    term = "unavailable next error zzqxwkplm"
    run(["search", term], 0, empty.replace("zzqxwkplm", term))
    run([*search, "--page", "2"], 2, empty)


def check_redirects():
    body = (Path(__file__).resolve().parents[1] / "tests/fixtures/empty.html").read_bytes()

    def read(destination, payload=body):
        def reply(url, **kwargs):
            return payload, "text/html", destination(url)

        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply):
            data = cli.lookup(["search", "zzqxwkplm"])
        return data.get("error", {}).get("code", 0)

    def equivalent(url):
        path, query = url.split("?")
        return path + "/?" + "&".join(reversed(query.split("&")))

    assert read(equivalent) == 0
    assert read(lambda url: url.split("?")[0]) == 6
    assert read(lambda url: url.split("&")[0]) == 6
    assert read(lambda url: url, b"") == 6


if __name__ == "__main__":
    check_redirects()
    check_empty()
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_listing_prices()
        check_compact_sku()
        check_inactive_cards()
        check_cli()
        report["checks"].extend(["volume prices and stores", "page coverage", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
