#!/usr/bin/env python3
"""Exercise book and search responses offline."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch
import cli
from smoke_test import PAGE, BOOK, check_fixture
from contract_test import audit_skill


def run(code, args, data):
    out = StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[data]), redirect_stdout(out):
        assert cli.main([*args, "--json"]) == code
    result = json.loads(out.getvalue())
    assert result["meta"]["source_url"].startswith(cli.BASE)
    assert result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and not result["results"]
    return result


def check_sale():
    sale = PAGE.replace('$49.99 NZD', '<span class="price-new">$27.99 NZD</span> '
                                      '<span class="price-old">$32.99 NZD</span>')
    data = run(0, ["search", "A & B"], sale)
    assert [row["price_nzd"] for row in data["results"]] == ["27.99", "50.00"]
    assert not data["meta"]["partial"]
    for broken in (sale.replace("$27.99 NZD", "?"), sale.replace('price-old', 'price-new'),
                   PAGE.replace('$49.99 NZD', '<span class="price-old">$32.99 NZD</span>')):
        data = run(0, ["search", "A & B"], broken)
        assert data["meta"]["partial"] and data["meta"]["skipped"] == ["result #1 (product 11)"]


def check_zero_footer():
    page = PAGE.replace("1 to 2 of 2 (1 Pages)", "0 to 0 of 0 (0 Pages)")
    search = ["search", "A & B"]
    meta = run(0, search, page)["meta"]
    assert meta["partial"] and meta["count_mismatch"] and not meta["paging_complete"]
    assert meta["total"] == meta["pages"] == 0 and meta["next_page"] is None
    assert meta["returned"] == meta["card_count"] == 2
    assert run(0, search, page.replace("49.99", "?"))["meta"]["skipped"] == ["result #1 (product 11)"]
    run(6, search + ["--page", "2"], page)
    run(6, search, page.replace("product-thumb", "unknown"))


def checks():
    check_sale()
    check_zero_footer()
    check_fixture()
    search = ["search", "A & B"]
    book = ["book", "11"]
    assert "A+%26+B" in run(0, search, PAGE)["meta"]["source_url"]
    assert run(0, book, BOOK)["results"][0]["isbn"] == "9780000000002"
    assert run(0, book, BOOK.replace("ISBN:", "Other:"))["results"][0]["isbn"] is None
    run(6, book, BOOK.replace('value="11"', 'value="12"'))
    run(6, book, BOOK.replace("NZD", "AUD"))
    run(2, ["book", "../cart"], BOOK)
    run(2, ["search", " "], PAGE)
    notice = "<p>There is no product that matches the search criteria.</p>"
    field = '<input type="text" name="search" value="A &amp; B" placeholder="Keywords">'
    empty = ('<html><body><div id="content"><h1>Search - A &amp; B</h1><label>Search Criteria</label>' + field
             + "<h2>Products meeting the search criteria</h2>" + notice + "</div></body></html>")
    doc = run(0, search, empty)
    assert doc["results"] == [] and doc["meta"]["total"] == 0
    link = '<a class="next" href="/more">2</a></body>'
    for old, new in ((notice, f"<!--{notice}-->"), (notice, f"<div hidden>{notice}</div>"), (notice, f"<template>{notice}</template>"),
                     (notice, f"<details>{notice}</details>"), (notice, notice + "<p>Search unavailable</p>"),
                     (notice, notice + "<p>The search is still loading</p>"), (notice, notice + "<div>"), (notice, "<div hidden/>" + notice),
                     (notice, '<p class="none">' + notice[3:]), ("<body>", "<body><style>#content p {display: none}</style>"),
                     ('id="content"', 'id="content" hidden'), ('id="content"', 'id="other"'),
                     ("</body>", link), ("</body>", '<button data-href="?page=2">Next</button></body>'),
                     ("</body>", "<p>Showing 1 to 1 of 1 (1 Pages)</p></body>"), ("</body>", "<column></i></column></body>"),
                     (field, ""), ('type="text"', 'type="hidden"'), ('value="A &amp; B" placeholder="Keywords"', 'placeholder="A &amp; B"'),
                     ('value="A &amp; B"', 'value="other"')):
        assert old in empty
        run(6, search, empty.replace(old, new, 1))
    run(6, search, PAGE.replace("</html>", link))
    run(6, search, PAGE.replace("</html>", "<p>Unable to load more listings</p></html>"))
    second = PAGE.replace("1 to 2 of 2 (1 Pages)", "16 to 17 of 17 (2 Pages)")
    assert run(0, search + ["--page", "2"], second)["meta"]["last"] == 17
    run(6, search, second)
    run(6, search, PAGE.replace("Showing", "Was"))
    run(6, search, PAGE.replace("</html>", ""))
    for bad in (PAGE.replace("49.99", "?"), PAGE.replace("product_id=12", "product_id=11")):
        data = run(0, search, bad)
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
        assert len(data["results"]) == 1
    run(4, search, cli.nzfetch.Blocked("403"))
    run(5, book, cli.nzfetch.FetchError("timeout"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="30")
    assert run(4, search, limited)["error"]["retry_after"] == "30"
    mismatch = PAGE.replace("1 to 2 of 2", "1 to 1 of 1")
    meta = run(0, search, mismatch)["meta"]
    assert meta["partial"] and meta["count_mismatch"] and not meta["paging_complete"]
    assert meta["total"] == 1 and meta["card_count"] == meta["returned"] == 2
    out = StringIO()
    with patch.object(cli.nzfetch, "fetch_text", return_value=mismatch), redirect_stdout(out):
        assert cli.main(search) == 0
    assert "Partial" in out.getvalue() and "2 cards" in out.getvalue()


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].extend(["book details", "search cards", "inconsistent footer", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
