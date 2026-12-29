#!/usr/bin/env python3
"""Exercise chair range and detail verification offline."""
import json
import sys
import io
from contextlib import redirect_stdout

from unittest.mock import patch

import cli
from smoke_test import ROOT, SLUG, SERIES, CHAIR, fixture_checks, invoke
from contract_test import audit_skill


def checks():
    fixture_checks()
    for rel in ("nofollow next", "prev"):
        invoke("ultra", pages=[SERIES.replace("</html>", f'<link rel="{rel}" href="?page=2"></html>')], expected=6)
    assert invoke("Ūltra", "“Ergohuman–Ultra Mesh”")["results"] == invoke("ultra", SLUG)["results"]
    invoke("ultra", SLUG + "-", expected=2)
    distinct = SLUG.replace("-mesh", "--mesh")
    pages = [p.replace(SLUG, distinct) for p in (SERIES, CHAIR)]
    assert invoke("ultra", distinct, pages=pages)["results"][0]["slug"] == distinct
    invoke("unknown", expected=2)
    for arg in ("", "ergohuman-no-such-product", "a/b", "--page"):
        invoke("ultra", arg, expected=2)
    for page in ("", SERIES.replace("2 products", "3 products"), SERIES[:-12], SERIES + "<link rel='next'>",
                 SERIES.replace("2026-", "2099-"), SERIES.replace("include GST", "exclude GST")):
        invoke("ultra", pages=[page], expected=6)
    for broken in (SERIES.replace("840.00", ""), SERIES.replace("840.00", "<del>840.00</del>"),
                   SERIES.replace("www.ergohuman.com.au/product", "example.org", 1)):
        data = invoke("ultra", pages=[broken])
        assert data["meta"]["partial"] and data["meta"]["skipped_positions"] == [1]
        assert data["meta"]["skipped_names"] == ["Ergohuman Ultra Black Edition"]
        assert data["results"][0]["slug"] == SLUG
        invoke("ultra", "ergohuman-ultra-black-edition", pages=[broken], expected=6)
    with patch.object(cli, "fetch", return_value=broken), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["ultra"]) == 0
    assert "Skipped 1" in out.getvalue() and "1 Ergohuman Ultra Black Edition" in out.getvalue()
    for change in (CHAIR.replace("790.00", "750.00"), CHAIR.replace(SLUG, "different"),
                   CHAIR.replace("Ultra Mesh", "Elite"), CHAIR.replace("AUD", "USD"),
                   CHAIR.replace('content="790"', 'content="780"'), CHAIR[:-12]):
        invoke("ultra", SLUG, pages=[SERIES, change], expected=6)
    for page in (CHAIR.replace("Dimensions", "Missing"), CHAIR.replace("<p>Max", "<li>Max")):
        doc = invoke("ultra", SLUG, pages=[SERIES, page])
        assert doc["meta"]["partial"] and doc["results"][0]["dimensions"] is None
    old = invoke("ultra", SLUG, pages=[SERIES, CHAIR.replace("2026-", "2017-")])
    assert old["meta"]["latest_data"].startswith("2017-") and "effective date unknown" in old["meta"]["note"]
    invoke("ultra", pages=[cli.nzfetch.Blocked("403")], expected=4)
    invoke("ultra", SLUG, pages=[SERIES, cli.nzfetch.FetchError("timeout")], expected=5)
    limited = invoke("ultra", pages=[cli.nzfetch.RateLimited("429", retry_after="20")], expected=4)
    assert limited["error"]["retry_after"] == "20"


def check_empty_results():
    page = SERIES.split('<div class="jl-wc-col')[0].replace("2 products", "0 products") + "</html>"
    invoke("ultra", pages=[page.replace('role="status"', 'hidden role="status"')], expected=6)
    empty = invoke("ultra", pages=[page])
    assert not empty["results"] and "No chairs listed" in empty["meta"]["note"]
    for warning in ("Unavailable", "Down for maintenance", '<a rel="next">', 'woocommerce-loop-product-link'):
        invoke("ultra", pages=[page.replace("</html>", warning + "</html>")], expected=6)


def check_sale():
    original = '<bdi><span>&#36;</span>790.00</bdi>'
    sale = ('<del aria-hidden="true"><bdi><span>&#36;</span>940.00</bdi></del> '
            '<span class="screen-reader-text">Original price was: &#036;940.00.</span>'
            '<ins aria-hidden="true">' + original + '</ins>'
            '<span class="screen-reader-text">Current price is: &#036;790.00.</span> <small></small>')
    listing, chair = (page.replace(original, sale) for page in (SERIES, CHAIR))
    badge = '<span class="custom-out-of-stock-badge">Out of Stock</span>'
    listing = listing.replace('<a href=', badge + '<a href=', 1)
    first, second = invoke("ultra", pages=[listing])["results"]
    assert first["stock_label"] == "Out of Stock" and first["original_price_aud"] is None
    assert second["stock_label"] is None and second["original_price_aud"] == "940.00"
    for extra in ('<div hidden>' + badge + '</div>', '<template>' + badge + '</template>'):
        hidden = listing.replace(badge, extra)
        assert invoke("ultra", pages=[hidden])["results"][0]["stock_label"] is None
    footer = listing.replace("</html>", f"<footer>{badge}</footer></html>")
    assert invoke("ultra", pages=[footer])["results"][1]["stock_label"] is None
    row, = invoke("ultra", SLUG, pages=[listing, chair])["results"]
    assert row["price_aud"] == "790.00" and row["original_price_aud"] == "940.00"
    invoke("ultra", SLUG, pages=[listing, chair.replace("940.00", "950.00")], expected=6)
    with patch.object(cli, "fetch", return_value=listing), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["ultra"]) == 0
    assert "Out of Stock" in out.getvalue() and "was AUD 940.00" in out.getvalue()
    for bad in (sale.replace("790.00", "750.00", 1), sale.replace("940.00", "740.00"),
                sale.replace("940.00", "970.00", 1), sale.replace("Current price", "Other price"),
                sale.replace("ins ", "ins hidden "), sale + " $ 800.00"):
        invoke("ultra", SLUG, pages=[SERIES, CHAIR.replace(original, bad)], expected=6)
    invoke("ultra", SLUG, pages=[listing, chair.replace('content="790"', 'content="940"')], expected=6)


def check_redirects():
    url = cli.BASE + cli.RANGES["ultra"] + "/"
    page = SERIES
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        canonical = url.replace(cli.HOST, cli.HOST + ":443").rstrip("/") + "/#top"
        fetch.return_value = (page.encode(), "text/html", canonical)
        assert cli.fetch(url) == page
        fetch.return_value = (page.encode(), "text/html", url.rstrip("/") + "/archive")
        assert cli.lookup(["ultra"])["error"]["code"] == 6


if __name__ == "__main__":
    check_sale()
    check_redirects()
    check_empty_results()
    report = audit_skill(ROOT)
    checks()
    print(json.dumps(report))
    sys.exit(0 if report["ok"] else 1)
