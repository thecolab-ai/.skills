#!/usr/bin/env python3
"""Exercise shoe and search responses offline."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch
import cli
from smoke_test import PAGE, SHOE, check_fixture
from contract_test import audit_skill


def run(code, args, data, final=None):
    out = StringIO()

    def fetch(url, **kwargs):
        if isinstance(data, Exception):
            raise data
        return data.encode(), "text/html", url if final is None else final

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch), redirect_stdout(out):
        assert cli.main([*args, "--json"]) == code
    result = json.loads(out.getvalue())
    assert result["meta"]["source_url"].startswith(cli.BASE)
    assert result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and not result["results"]
    return result


def checks():
    check_fixture()
    query = ["search", "A & B"]
    sizes = ["sizes", "test-shoe"]
    assert "A+%26+B" in run(0, query, PAGE)["meta"]["source_url"]
    literal = run(0, ["search", "women's", "--literal"], PAGE.replace("A &amp; B", "women&#39;s"))
    assert "q=women%27s&" in literal["meta"]["source_url"]
    assert run(0, sizes, SHOE)["results"][0]["url"].endswith("?variant=202")
    currency = '<script>Shopify.currency = {"active":"NZD"};</script>'
    price = '<span class="ProductItem__Price Price Text--subdued" data-money-convertible>$319.90</span>'
    start = '<span class="ProductItem__Price Price Text--subdued">From <span data-money-convertible>$320</span></span>'
    stack = '<span class="ProductItem__ShoeSpecLabel">Stack Offset</span><span>34/26 - 8 mm</span>'
    page = currency + PAGE.replace("</h3>", "</h3>" + price + stack, 1).replace("</html>", start + "</html>")
    priced = run(0, query, page)
    withdrawn = page.replace(price, "<del>" + price + "</del>")
    assert run(0, query, withdrawn)["results"][0]["price_nzd"] is None
    a, b = priced["results"]
    with patch.object(cli, "lookup", return_value=priced), redirect_stdout(StringIO()) as out:
        assert cli.main(query) == 0
    assert "from NZD 320.00" in out.getvalue() and "stack offset 34/26 - 8 mm" in out.getvalue()
    assert a["stack_offset"] == "34/26 - 8 mm" and a["price_nzd"] == "319.90" and not a["price_from"]
    assert b["price_nzd"] == "320.00" and b["price_from"] and b["stack_offset"] is None
    assert run(0, query, page.replace("NZD", "AUD"))["results"][0]["price_nzd"] is None
    weight = '<span class="ProductItem__ShoeSpecLabel">Weight</span><span>250 g</span>'
    assert run(0, sizes, SHOE.replace("</html>", weight + "</html>"))["meta"]["weight"] == "250 g"
    d = run(0, ["search", "“GĒL–Trabuco”"], PAGE.replace("A &amp; B", "gel trabuco"))
    assert "q=gel+trabuco&" in d["meta"]["source_url"]
    d = run(0, query, PAGE.replace("_pos=2", "_pos=9"))
    assert d["meta"]["skipped"] == ["unexpected position 9 (Other shoe)"]
    d = run(0, query, PAGE.replace("_pos=1", "_pos=" + "1" * 5000))
    assert d["meta"]["skipped"] == ["position 1"] and d["meta"]["returned"] == 1
    d = run(0, sizes, SHOE.replace('value="201"', 'value="' + "1" * 5000 + '"'))
    assert d["meta"]["skipped"] == ["variant 2 (6.5)"] and d["meta"]["returned"] == 1
    for args in (["search", ""], query + ["--page", "0"], ["sizes", "../cart"]):
        run(2, args, PAGE)
    run(6, query, "<p>No results could be found for A &amp; B</p></html>")
    run(6, ["search", "wrong"], PAGE)
    second = PAGE.replace("2 results", "38 results").replace("_pos=1", "_pos=37").replace("_pos=2", "_pos=38")
    second = second.replace("</html>", '<span class="Pagination__NavItem is-active">2</span></html>')
    run(6, query, second)
    for conflict in (second.replace("38 results", "39 results"), second.replace("38 results", "37 results"),
                     second.replace("</html>", "<a rel='next' href='?page=3'>Next</a></html>")):
        run(6, query + ["--page", "2"], conflict)
    assert run(0, query + ["--page", "2"], second)["meta"]["next_page"] is None
    for old, new in (("other-shoe", "test-shoe"), ("_pos=1", "renamed")):
        d = run(0, query, PAGE.replace(old, new))
        assert d["meta"]["partial"] and d["meta"]["skipped_count"] == 1 and len(d["results"]) == 1
    for old, new in (("NZD", "AUD"), ("2024-", "2099-"), ("test-shoe", "other"),
                     ("</html>", ""), ("US Sizes", "UK Sizes"), ("28000", "0")):
        run(6, sizes, SHOE.replace(old, new))
    for old, new in (("28000", "123"), ("true", "false"), ("7 - $280.00", "9 - $280.00")):
        d = run(0, sizes, SHOE.replace(old, new, 1))
        assert d["meta"]["partial"] and d["meta"]["skipped_count"] == 1
        assert d["results"][0]["size_us"] == "6.5"
    run(4, query, cli.nzfetch.Blocked("403"))
    run(6, sizes, cli.nzfetch.UnexpectedReply("HTTP 404"))
    for attrs in ('data-value="202"', 'DISABLED value="202"'):
        d = run(0, sizes, SHOE.replace('value="202"', attrs))
        assert d["meta"]["skipped"] == ["variant 1 (7)"]
    d = run(0, sizes, SHOE.replace('value="202"', 'data-disabled="false" value="202"'))
    assert d["meta"]["returned"] == 2
    run(5, sizes, cli.nzfetch.FetchError("timeout"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="30")
    assert run(4, sizes, limited)["error"]["retry_after"] == "30"
    out = StringIO()
    reply = (SHOE.replace("true", "false").encode(), "", cli.product_url("test-shoe"))
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply), redirect_stdout(out):
        assert cli.main(sizes) == 0
    assert "Partial" in out.getvalue() and "variant 1 (7)" in out.getvalue()


def check_empty_results():
    page = (Path(__file__).resolve().parents[1] / "tests/fixtures/empty.html").read_text()
    query = ["search", "zzqxxvvq"]
    path = cli.BASE + "/search"
    result = run(0, query, page, final=path + "?page=1&q=zzqxxvvq&type=product")
    assert result["results"] == [] and "No products listed" in result["meta"]["note"]
    reply = (page.encode(), "text/html", result["meta"]["source_url"])
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply), redirect_stdout(StringIO()) as out:
        assert cli.main(query) == 0 and "No products listed" in out.getvalue()
    run(2, [*query, "--page", "2"], page)
    run(6, query, page, final=path + "/?q=zzqxxvvq&type=product&page=1")
    run(6, query, page, final=path + "?type=product&page=1")
    run(6, query, page, final=path + "?q=zzqxxvvq&type=product&page=2")
    run(6, query, page.replace("<main", "<p>Under maintenance</p><main"))
    run(6, query, page.replace("zzqxxvvq", "different"))
    run(6, query, page.replace('class="EmptyState"', 'class="Offline"'))
    run(6, ["search", "A & B"], PAGE.split('<div class="Grid__Cell')[0].replace("2 results", "0 results") + "</html>")
    for link in ("rel='next'", 'rel="alternate next"', 'href="/products/test-shoe"', "href='?page=2'"):
        run(6, query, page.replace("</main>", f"<a {link}></a></main>"))


if __name__ == "__main__":
    check_empty_results()
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].extend(["NZD prices and US sizes", "search cards", "page range", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
