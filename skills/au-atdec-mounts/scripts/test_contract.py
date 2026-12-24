#!/usr/bin/env python3
"""Exercise catalogue verification offline."""
import json
import sys
from unittest.mock import patch

import cli
from smoke_test import ROOT, PAGE, fixtures, invoke
from contract_test import audit_skill


def checks():
    fixtures()
    for args in (["ceiling"], ["desk", "--page", "0"], ["floor", "--page", "bad"]):
        invoke(*args, expected=2)
    for page in ("", PAGE[:-12], PAGE.replace("AUD", "USD"), PAGE.replace("No filters", "Two filters"),
                 PAGE.replace('rel="next"', 'rel="other"'), PAGE.replace("107\"", "2\""),
                 PAGE.replace('class="product"', 'class="other"', 1)):
        invoke("desk", page=page, expected=6)
    invoke("desk", "--page", "2", expected=6)
    empty = """<html><link rel='canonical' href='https://atdec.com.au/desk-mounts/?page=10' />
        <body data-currency-code="AUD"><p>No filters applied</p>
        <p data-no-products-notification role="alert">
            There are no products listed under this category.
        </p></body></html>"""
    error = invoke("desk", "--page", "10", page=empty, expected=2)["error"]
    assert error["type"] == "invalid_input" and "Page 10 is out of range" in error["message"]
    doc = invoke("desk", page=empty.replace("?page=10", ""))
    assert doc["results"] == [] and doc["meta"]["total"] == 0
    for bad in ("<link rel='next' href='/desk-mounts/?page=2'>", "<a href='/desk-mounts/?page=2'>Next</a>",
                "<p>Unable to load products</p>", "</ul>", "<article>"):
        invoke("desk", page=empty.replace("?page=10", "").replace("</body>", bad + "</body>"), expected=6)
    invoke("desk", "--page", "10", page=empty.replace("data-no-products-notification", ""), expected=6)
    notice = empty[empty.index("<p data-no-products"):empty.index("</body>")]
    for wrapper in ("<!--{}-->", "<div hidden>{}</div>"):
        invoke("desk", "--page", "10", page=empty.replace(notice, wrapper.format(notice)), expected=6)
    final = PAGE.replace("desk-mounts/'", "desk-mounts/?page=2'").replace('rel="next"', 'rel="prev"')
    final = final.replace('page-number="1"', 'page-number="2"').replace('products="107"', 'products="4"')
    meta = invoke("desk", "--page", "2", page=final)["meta"]
    assert meta["paging_finished"] and meta["next_page"] is None
    for link in ("<link rel='next' href='/desk-mounts/?page=3'>", "<a href='/desk-mounts/?page=3'>Next</a>"):
        invoke("desk", "--page", "2", page=final.replace("</html>", link + "</html>"), expected=6)
    price = PAGE[PAGE.index("<span data"):PAGE.index("</span>") + len("</span>")]
    for wrapper in ("<!--{}-->", "<div hidden>{}</div>", '<div style="display: none;">{}</div>'):
        hidden = wrapper.format(price)
        bad = PAGE.replace(price, hidden + "<span>Price on application</span>")
        data = invoke("desk", page=bad)
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
        assert data["meta"]["skipped"][0]["model"] == "Example White"
        assert [r["model"] for r in data["results"]] == ["Example Black"]
        assert not invoke("desk", page=PAGE.replace(price, hidden + price))["meta"]["partial"]
    link = 'href="https://atdec.com.au/example-w/"'
    for bad in (PAGE.replace(link, "data-" + link),
                PAGE.replace("819.50", ""), PAGE.replace("819.50", "<del>819.50</del>"),
                PAGE.replace('price="819.5"', 'price="850"'), PAGE.replace("example-w/", "invalid?"),
                PAGE.replace("White</a>", "Blue</a>"), PAGE.replace("atdec.com.au/example-w", "example.org")):
        data = invoke("desk", page=bad)
        assert data["meta"]["partial"] and data["meta"]["skipped"][0]["position"] == 1
        assert data["meta"]["returned"] == 1 and data["results"][0]["price_aud"] == "1078.00"
    # Different models pointing to the same URL leave neither card trustworthy.
    duplicate = PAGE.replace("example-w/", "Example-B")
    third = PAGE[PAGE.index('<li class="product">'):PAGE.index("</li>") + 5]
    third = third.replace('position="1"', 'position="3"').replace("White", "Silver").replace("example-w/", "silver/")
    for label in ("Example White", "<span>Example White</span>", "", "Example <strong>White</strong>"):
        conflict = duplicate.replace("Example White</a>", label + "</a>")
        invoke("desk", page=conflict, expected=6)
        with patch.object(cli, "PAGE_SIZE", 3):
            data = cli.parse(conflict.replace("</ul>", third + "</ul>"), cli.BASE + "desk-mounts/", 1)
        assert [r["model"] for r in data["results"]] == ["Example Silver"]
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 2
        assert [(s["position"], s["model"]) for s in data["meta"]["skipped"]] == [
            (1, "Example White"), (2, "Example Black")]
    invoke("desk", page=PAGE.replace(link, 'href="https://atdec.com.au/Example-B" data-' + link), expected=6)
    invoke("desk", page=cli.nzfetch.Blocked("403"), expected=4)
    invoke("desk", page=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = invoke("desk", page=cli.nzfetch.RateLimited("429", retry_after="20"), expected=4)
    assert limited["error"]["retry_after"] == "20"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    checks()
    print(json.dumps(report))
    sys.exit(0 if report["ok"] else 1)
