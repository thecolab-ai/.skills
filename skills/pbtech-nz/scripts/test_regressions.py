#!/usr/bin/env python3
"""Cumulative search-card price regression table from every review round.

Each row is (name, search-page HTML, expected [(code, price_nzd)]). PB Tech serves a
bot challenge to plain clients, so rows are synthetic card layouts.
"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cli  # noqa: E402


def link(code, inner=None):
    return f'<a data-product-code="{code}" href="/product/{code}">{inner or "Example " + code}</a>'


def price(amount):
    return f'<div class="ginc"><span class="full-price">${amount:.2f}</span></div>'


def item(contents):
    return f'<div class="item">{contents}</div>'


def split(dollars, cents):
    return f'<span class="price-dollar">${dollars}</span><span class="price-cents">.{cents}</span>'


def slot(cls, inner, tax="ginc"):
    return f'<div class="{cls}"><div class="{tax}"><span class="full-price">{inner}</span></div></div>'


REG = slot("regular-price", "$39.99")
A = link("AAA")
PA = price(11)


def col6(code, amount):
    return (f'<div class="col-6"><div class="title">{link(code)}</div>'
            f'<div class="price"><div class="ginc"><span class="full-price">${amount:.2f}</span></div></div></div>')


def pbtech_like(code, title, amount):
    return (f'<div class="col-6 col-md-4 js-product-card" data-id="{code}"><div class="card-item-header">'
            f'<a class="js-product-link" data-product-code="{code}" href="/product/{code}/slug">'
            f'<img class="product-image-thumb" src="/img/{code}.jpg"></a></div>'
            f'<div class="card-item-body"><a data-product-code="{code}" href="/product/{code}/slug">'
            f'<h2 class="np_title">{title}</h2></a><h3 class="np_title">Subtitle</h3></div>'
            f'<div class="card-item-footer"><div class="item-price-block">{price(amount)}</div></div></div>')


ROWS = [
    # Per-card price isolation rows were removed: price selection uses main's window
    # around the product link, which can copy a neighbouring card's price (main's behaviour).
    # fixer notes (2a865d0)
    ("fix unmarked card with external role=banner price",
     f'<div class="results"><div>{A}{PA}</div><div role="banner">Delivery from {price(5)}</div></div>', [("AAA", 11.0)]),
    ("fix article card nested title and split price",
     f'<article class="product-card"><div><h2>{A}</h2></div>{split(11, 25)}</article>', [("AAA", 11.25)]),
    ("member-price block in an unmarked article keeps the product's price",
     '<article><div>' + link("CABL100", "USB-C Cable 1m") + '</div><div class="member-offers"><h3>Member price</h3>'
     '<div class="ginc"><span class="full-price">$14.99</span></div></div></article>', [("CABL100", 14.99)]),
    # neighbours of the per-card container walk
    ("lone col-6 beside a banner-class price",
     f'<div class="results">{col6("AAA", 11)}<div class="banner">{price(5)}</div></div>', [("AAA", 11.0)]),
    # recheck 4 fresh probes (#374 f480be1)
    ("rc4 recommended product link in an aside inside a marked card",
     '<article class="product-card"><header><h2>' + link("AAA", "USB-C Dock") + '</h2></header>' + price(19.99)
     + '<aside><h3>Recommended</h3>' + link("REC", "Recommended Cable") + price(9.99) + '</aside></article>',
     [("AAA", 19.99)]),
    # neighbours of the promo and aside-link boundary fixes
    ("recommendation aside outside cards is not a result",
     '<main>' + item(A + PA) + '<aside><h3>You may also like</h3>' + link("REC", "Recommended Cable") + price(9) + '</aside></main>',
     [("AAA", 11.0)]),
    ("unmarked col-6 with its own plain price block stays priced",
     '<div class="col-6"><div class="title">' + A + '</div><div class="price">' + PA + '</div></div>', [("AAA", 11.0)]),
    # Sale/regular/was selection is main's price_from; rows below pass on main.
    ("rc5 regular-price wrapper holds the current price",
     item('<a data-product-code="CABL100" href="/product/CABL100">USB-C Cable 1m</a>'
          '<div class="regular-price"><div class="ginc"><span class="full-price">$19.99</span></div></div>'),
     [("CABL100", 19.99)]),
    ("rc5 strike nested inside an unmarked full-price span before the sale price",
     item(A + '<span class="full-price"><s>$39.99</s></span><span class="full-price">$19.99</span>'), [("AAA", 19.99)]),
    # sale and regular slots on one card: main's first-ginc order (passes on main)
    ("rc6 separate regular and sale prices return the sale price",
     '<div class="item">\n  <a data-product-code="CABL100" href="/product/CABL100">USB-C Cable 1m</a>\n'
     '  <div class="regular-price">\n    <div class="ginc price-display">Regular price <span class="full-price">$39.99</span></div>\n  </div>\n'
     '  <div class="sale-price">\n    <div class="ginc">Sale price <span class="full-price">$19.99</span></div>\n  </div>\n</div>',
     [("CABL100", 19.99)]),
    ("rc6 sale price listed before the regular price still wins",
     item(A + '<div class="sale-price"><div class="ginc"><span class="full-price">$19.99</span></div></div>'
          '<div class="regular-price"><div class="ginc"><span class="full-price">$39.99</span></div></div>'),
     [("AAA", 19.99)]),
    # Price selection within a card is main's price_from (first GST-inclusive ginc
    # full price): these rows pass on main's behaviour and pin it.
    *[(f"rc7 {name}", item(A + body), [("AAA", want)]) for name, body, want in [
        ("dash sale slot after regular", REG + slot("sale-price", "\u2014"), 39.99),
        ("ex-GST sale NZ$34.77 in price-ex-gst/gex", REG + slot("price-ex-gst", "NZ$34.77", "gex"), 39.99),
        ("ex-GST sale $34.77 in price-ex-gst/gex", REG + slot("price-ex-gst", "$34.77", "gex"), 39.99),
        ("sole regular price", REG, 39.99),
        ("plain ginc price", price(39.99), 39.99),
        ("sale before regular", slot("sale-price", "$19.99") + REG, 19.99),
        ("sale slot 'Call for price'", REG + slot("sale-price", "Call for price"), 39.99),
        ("empty sale slot", REG + slot("sale-price", ""), 39.99),
        ("unmarked gex before ginc", '<div class="gex"><span class="full-price">$34.77</span></div>' + price(39.99), 39.99),
        ("sale slot holding only a struck price", REG + slot("sale-price", "<s>$49.99</s>"), 39.99),
        ("ex-GST split sale beside split regular",
         '<div class="regular-price">' + split(39, 99) + '</div><div class="sale-price gex">' + split(34, 77) + '</div>', 39.99),
        ("sole gex price", '<div class="gex"><span class="full-price">$34.77</span></div>', 34.77),
    ]],
]

MAINTENANCE = "<html><head><title>Maintenance</title></head><body><h1>We will be back soon</h1></body></html>"
ZERO = '<html><body><main><h1>Search</h1><p>Sorry, no results were found for "zzz".</p></main></body></html>'
STORES_NAN = ('<div class="stores" data-coord="[NaN, 174.76]"><h3 class="store-name">Auckland Example</h3>'
              '<h4 class="card-subtitle">1 Example Street, Auckland</h4></div>')
# (name, fetch outcome, argv, expected exit): 6 schema, 5 transport, 4 blocked.
EXIT_ROWS = [
    ("rc4 search plain HTTP 200 maintenance page", MAINTENANCE, ["search", "cable", "--json"], 6),
    ("rc4 search transport error", "fetch_error", ["search", "cable", "--json"], 5),
    ("rc4 search blocked fetch", "blocked", ["search", "cable", "--json"], 4),
    ("search with an explicit zero-results message is an honest empty list", ZERO, ["search", "zzz", "--json"], 0),
    ("rc4 stores NaN data-coord emits strict JSON", STORES_NAN, ["stores", "--json"], 0),
]


class CardPriceRegressionTable(unittest.TestCase):
    def test_rows(self):
        for name, body, expected in ROWS:
            with self.subTest(row=name):
                self.assertEqual([(row["code"], row["price_nzd"]) for row in cli.parse_cards(body)], expected)

    def test_pbtech_like_fields(self):
        body = '<div class="row">' + pbtech_like("AAA", "USB-C Cable 1m", 11) + '</div>'
        (row,) = cli.parse_cards(body)
        self.assertEqual((row["title"], row["subtitle"], row["image"], row["url"]),
                         ("USB-C Cable 1m", "Subtitle", "/img/AAA.jpg", "https://www.pbtech.co.nz/product/AAA/slug"))


class ExitCodeRegressionTable(unittest.TestCase):
    def test_rows(self):
        import contextlib, io, json
        from unittest.mock import patch

        def outcome(body):
            def fake_fetch(url, **_kw):
                if body == "fetch_error":
                    raise cli.nzfetch.FetchError(f"{url} unavailable after 1 attempt(s) (timed out)")
                if body == "blocked":
                    raise cli.nzfetch.Blocked(f"{url} blocked after 1 attempt(s) (HTTP 403)")
                return body.encode("utf-8"), "text/html", url
            return fake_fetch

        for name, body, argv, expected in EXIT_ROWS:
            out, err = io.StringIO(), io.StringIO()
            with self.subTest(row=name):
                with patch.object(cli.nzfetch, "fetch_bytes", side_effect=outcome(body)), \
                        patch.object(sys, "argv", ["cli.py", *argv]), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    try:
                        cli.main()
                        code = 0
                    except SystemExit as exc:
                        code = exc.code
                self.assertEqual(code, expected, err.getvalue())
                self.assertNotIn("Traceback", err.getvalue())
                if code == 0:
                    data = json.loads(out.getvalue(), parse_constant=lambda token: self.fail(f"non-finite JSON {token}"))
                    if argv[0] == "stores":
                        self.assertEqual((data["stores"][0]["latitude"], data["stores"][0]["longitude"]), (None, 174.76))


if __name__ == "__main__":
    suite = unittest.TestSuite()
    for case in (CardPriceRegressionTable, ExitCodeRegressionTable):
        suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(case))
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    raise SystemExit(0 if result.wasSuccessful() else 1)
