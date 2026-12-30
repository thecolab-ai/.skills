#!/usr/bin/env python3
"""Deterministic unit and filter checks."""
from contextlib import redirect_stdout
from io import StringIO
import json
from html import escape
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SEARCH, PRODUCT, check_fixture


def run(args, code, page=SEARCH):
    output = StringIO()
    with patch.object(cli, "fetch_reply", side_effect=[page]), redirect_stdout(output):
        assert cli.main([*args, "--json"]) == code
    result = json.loads(output.getvalue())
    assert result["meta"]["source_url"].startswith(cli.BASE)
    assert result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["results"] == [] and result["error"]["code"] == code
    return result


def check_cli():
    check_fixture()
    search = ["search", "sample"]
    product = ["product", "test-fabric"]
    with patch.object(cli, "PAGE_SIZE", 1):
        assert not run(search, 0)["meta"]["paging_complete"]
        second = SEARCH.replace(">1</a>", ">2</a>").replace('aria-label="Next page"', "")
        assert run(search + ["--page", "2"], 0, second)["meta"]["paging_complete"]
        run(search + ["--page", "2"], 6)
        run(search + ["--page", "3"], 2)
        run(["search", "other"], 6)
        assert run(search, 0, SEARCH.replace("per metre", "per roll"))["results"][0]["per"] == "roll"
        run(search, 6, SEARCH.replace("per metre", "per yard"))
    for raw, printed in (("24.5", "24.50"), ("8.0", "8.00"), ("60.0", "60.00")):
        page = PRODUCT.replace("$10.00", "$" + printed).replace("10.00", raw).replace("per metre", "per roll")
        row = run(product, 0, page)["results"][0]
        assert row["price_nzd"] == printed and row["per"] == "roll"
    card = SEARCH.split('<div id="product_')[1].split('<div class="plp-pagination')[0]
    full = SEARCH.split('<div class="plp-pagination')[0] + '<div id="product_' + card.replace("test-fabric", "other") + "</html>"
    for tag in ("del", "s", "strike", 'span style="text-decoration: line-through"', 'b class="line-through"'):
        withdrawn = full.replace("$10.00", f"<{tag}>$10.00</{tag.split()[0]}>", 1)
        result = run(search, 0, withdrawn)
        assert result["meta"]["partial"] and result["meta"]["skipped"] == ["card 1 test-fabric"]
        assert [r["handle"] for r in result["results"]] == ["other"]
    for broken in (full.replace("per metre", "per yard", 1), full.replace("component-name", "new-name", 1),
                   full.replace('id="product_', 'id="changed_', 1)):
        meta = run(search, 0, broken)["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["returned"] == 1
    old = cli.one(r'data-variants="([^"]+)"', PRODUCT)
    variants = json.loads(old)
    blue = dict(variants[-1], option_values=[{"presentation": "Blue"}])
    for extra in ([dict(blue, in_stock=None)], [blue, blue]):
        page = PRODUCT.replace(escape(old), escape(json.dumps(variants + extra)))
        meta = run(product, 0, page)["meta"]
        assert meta["partial"] and meta["skipped_count"] == len(extra) and meta["returned"] == 1
        assert "Blue" in meta["skipped"][0]
        out = StringIO()
        with patch.object(cli, "fetch_reply", return_value=page), redirect_stdout(out):
            assert cli.main(product) == 0
        assert "Partial" in out.getvalue() and "Blue" in out.getvalue()
    run(search, 6, "<h6>No results found</h6></html>")
    run(["product", "../wrong"], 2)
    item = run(product, 0, PRODUCT.replace("per metre", "per item"))
    assert item["results"][0]["per"] == "item"
    for old, new in (("NZD", "AUD"), ("in_stock", "unknown"), ("$10.00", "$12.00"),
                     ("</html>", ""), ("test-fabric", "wrong"), ("per metre", "per yard")):
        run(product, 6, PRODUCT.replace(old, new))
    run(search, 6, "")
    run(search, 5, cli.nzfetch.FetchError("timeout"))
    run(search, 4, cli.nzfetch.Blocked("blocked"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run(search, 4, limited)["error"]["retry_after"] == "60"


def check_empty():
    empty = (Path(__file__).resolve().parents[1] / "tests/fixtures/empty.html").read_text(encoding="utf-8")
    query = "next zzqxv94726"
    for flags in (["--json"], []):
        args = ["search", query] + flags
        out = StringIO()
        with (patch.object(cli, "fetch_reply", side_effect=[empty]),
              redirect_stdout(out)):
            assert cli.main(args) == 0, out.getvalue()
        text = out.getvalue()
        if flags:
            data = json.loads(text)
            assert data["results"] == [] and data["meta"]["source_url"]
        assert "No products listed" in text
    run(["search", "other"], 6, empty)
    run(["search", query], 6, empty.replace("</main>", "Unable to load</main>"))
    run(["search", query, "--page", "2"], 2, empty)
    run(["search", query], 6, empty.replace("Please try another search.", "Maintenance"))
    run(["search", query], 6, empty.replace("</main>", '<a rel="next">More</a></main>'))
    controls = ('<div id="filter-by-overlay">FILTER BY price Less than $1 $1 - $10 CLEAR ALL DONE '
                'SORT BY DEFAULT NEWEST FIRST PRICE (HIGH - LOW) PRICE (LOW - HIGH)</div>')
    run(["search", query], 0, empty.replace("</main>", controls + "</main>"))
    run(["search", query], 6, empty.replace("</main>", controls + "Service temporarily down</main>"))
    run(["search", query], 6, empty.replace('<div data-hook', '<div hidden data-hook'))
    for tag in ('<main ', '<h6 ', '<p '):
        run(["search", query], 6, empty.replace(tag, tag + 'hidden '))
    run(["search", query], 6, empty.replace('plp-not-found-header', 'plp-not-found-header d-none'))
    for conflict in ('<a href="https://www.backstreetbargains.co.nz/products/test-fabric">Fabric</a>',
                     '<div class="alert">Service temporarily down</div>'):
        run(["search", query], 6, empty.replace("</main>", conflict + "</main>"))


def check_keywords_and_details():
    empty = (Path(__file__).resolve().parents[1] / "tests/fixtures/empty.html").read_text(encoding="utf-8")
    run(["search", " ’— "], 2)
    with patch.object(cli, "PAGE_SIZE", 1):
        run(["search", "“Sāmple”"], 0)
        run(["search", "t–shirt"], 0, SEARCH.replace("SAMPLE", "T-SHIRT"))
        for term, literal, fallback in (("polar–fleece", "polar-fleece", "polar fleece"), ("kid’s", "kid's", "kids")):
            first = empty.replace("next zzqxv94726", escape(literal))
            second = SEARCH.replace("SAMPLE", fallback.upper())
            with patch.object(cli, "fetch_reply", side_effect=[first, second]) as fetch:
                result = cli.lookup(["search", term])
            assert result["meta"]["total"] == 2 and fetch.call_count == 2
            assert cli.parse_qsl(cli.urlsplit(result["meta"]["source_url"]).query)[0] == ("keywords", fallback)
            run(["search", term], 6, empty)
            run(["search", term], 5, cli.nzfetch.FetchError("timeout"))
            with patch.object(cli, "fetch_reply", side_effect=[first, first]):
                assert cli.lookup(["search", term])["error"]["code"] == 6
            with patch.object(cli, "fetch_reply", side_effect=[first, empty.replace("next zzqxv94726", fallback)]):
                assert cli.lookup(["search", term, "--page", "2"])["error"]["code"] == 2
    description = ('<div id="product-description-long"><p>Product Composition: 100% Linen.&nbsp; Width 140cm</p>'
                   '<p>Fabric weight: 150 GSM</p><p>Length: 1m normally $20</p><p><s>Width: 175cm</s></p>'
                   '<p>Suggested projects: shirts</p></div>')
    product = ["product", "test-fabric"]
    page = PRODUCT.replace("</html>", description + "</html>")
    assert run(product, 0, page)["meta"]["specifications"] == [
        "Product Composition: 100% Linen. Width 140cm", "Fabric weight: 150 GSM"]
    assert run(product, 0, PRODUCT)["meta"]["specifications"] == []
    with patch.object(cli, "fetch_reply", return_value=page), redirect_stdout(StringIO()) as out:
        assert cli.main(product) == 0
    assert "Width 140cm" in out.getvalue() and "$20" not in out.getvalue()
    for tag in ('<p hidden>', '<p style="display:none">', '<p style="text-decoration:line-through">'):
        hidden = page.replace('<p>Fabric weight', tag + 'Fabric weight')
        assert run(product, 0, hidden)["meta"]["specifications"] == ["Product Composition: 100% Linen. Width 140cm"]
    for wrapper in ("<!--{}-->", "<template>{}</template>", "<del>{}</del>"):
        stale = page.replace("<p>Fabric weight: 150 GSM</p>", wrapper.format("<p>Fabric weight: 150 GSM</p>"))
        assert run(product, 0, stale)["meta"]["specifications"] == ["Product Composition: 100% Linen. Width 140cm"]


def check_page_spelling():
    empty = (Path(__file__).resolve().parents[1] / "tests/fixtures/empty.html").read_text(encoding="utf-8")
    second = SEARCH.replace("SAMPLE", "T SHIRT").replace(">1</a>", ">2</a>").replace('aria-label="Next page"', "")
    first = second.replace("T SHIRT", "T-SHIRT").replace("2 RESULTS", "1 RESULT").replace(">2</a>", ">1</a>")
    responses = {("t-shirt", "2"): empty.replace("next zzqxv94726", "t-shirt"),
                 ("t-shirt", "1"): first, ("t shirt", "2"): second}

    def fetch(url):
        params = dict(cli.parse_qsl(cli.urlsplit(url).query))
        return responses[params["keywords"], params["page"]]

    with patch.object(cli, "PAGE_SIZE", 1), patch.object(cli, "fetch_reply", side_effect=fetch):
        args = ["search", "t-shirt", "--page", "2"]
        assert cli.lookup(args).get("error", {}).get("code") == 2
        responses["t-shirt", "1"] = responses["t-shirt", "2"]
        assert cli.lookup(args)["meta"]["page"] == 2


def check_redirects():
    body = (Path(__file__).resolve().parents[1] / "tests/fixtures/empty.html").read_bytes()
    args = ["search", "next zzqxv94726"]

    def redirected(url, **kwargs):
        path, query = url.split("?")
        pairs = reversed(query.replace("+", "%20").split("&"))
        return body, "text/html", path + "/?" + "&".join(pairs)

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=redirected) as fetch:
        reply = cli.lookup(args)
        assert "error" not in reply and reply["results"] == []
        url = fetch.call_args.args[0]
    for final in (url.split("?")[0], url.replace("keywords=", "other="),
                  url.replace("page=1", ""), url + "&keywords=other"):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "text/html", final)):
            error = cli.lookup(args)["error"]
            assert error["code"] == 6 and "Redirect" in error["message"]


if __name__ == "__main__":
    check_page_spelling()
    check_keywords_and_details()
    check_redirects()
    check_empty()
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_cli()
        report["checks"].extend(["fabric options", "page coverage", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
