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
A, B, C = link("AAA"), link("BBB"), link("CCC")
PA, PB = price(11), price(22)
IMAGE = '<a data-product-code="AAA" href="/product/AAA"><img class="product-image-thumb" src="/aaa.jpg"></a>'
ASIDE = '<aside>Delivery from <span class="full-price">$5.00</span></aside>'


def col6(code, amount):
    return (f'<div class="col-6"><div class="title">{link(code)}</div>'
            f'<div class="price"><div class="ginc"><span class="full-price">${amount:.2f}</span></div></div></div>')


def article_header(code, amount):
    return f'<article class="product-card"><header>{link(code)}</header><p>Spec</p>{price(amount)}</article>'


def pbtech_like(code, title, amount):
    return (f'<div class="col-6 col-md-4 js-product-card" data-id="{code}"><div class="card-item-header">'
            f'<a class="js-product-link" data-product-code="{code}" href="/product/{code}/slug">'
            f'<img class="product-image-thumb" src="/img/{code}.jpg"></a></div>'
            f'<div class="card-item-body"><a data-product-code="{code}" href="/product/{code}/slug">'
            f'<h2 class="np_title">{title}</h2></a><h3 class="np_title">Subtitle</h3></div>'
            f'<div class="card-item-footer"><div class="item-price-block">{price(amount)}</div></div></div>')


ROWS = [
    # pre-review contract rows
    ("image anchor before title, unpriced card 1",
     item(IMAGE + link("AAA")) + item(B + price(299)), [("AAA", None), ("BBB", 299.0)]),
    # round 1 (#374 95f03fb): trailing price must not bleed into the next card
    ("r1 prices after anchors", item(A + PA) + item(B + PB), [("AAA", 11.0), ("BBB", 22.0)]),
    ("r1 three cards, last unpriced", item(A + PA) + item(B + PB) + item(C), [("AAA", 11.0), ("BBB", 22.0), ("CCC", None)]),
    # recheck 1 (#374 891b70a)
    ("rc1 prices before anchors", item(PA + A) + item(PB + B), [("AAA", 11.0), ("BBB", 22.0)]),
    ("rc1 prices before anchors in products-grid",
     '<div class="products-grid">' + item(PA + A) + item(PB + B) + item(C) + '</div>',
     [("AAA", 11.0), ("BBB", 22.0), ("CCC", None)]),
    # recheck 2 (#374 c0af1e4)
    ("rc2 mixed order and unpriced card", item(A + PA) + item(PB + B) + item(C), [("AAA", 11.0), ("BBB", 22.0), ("CCC", None)]),
    ("rc2 nested title and image anchor", item(f"<h2>{A}</h2><figure>{IMAGE}</figure>" + PA) + item(B + PB),
     [("AAA", 11.0), ("BBB", 22.0)]),
    ("rc2 control lone result beside $5 aside",
     f'<section>{ASIDE}{item(A + "<span class=\"full-price\">$11.00</span>")}</section>', [("AAA", 11.0)]),
    # fixer notes (2a865d0)
    ("fix bare result with adjacent delivery aside", f"<div>{A}{ASIDE}</div>", [("AAA", None)]),
    ("fix unmarked card with external role=banner price",
     f'<div class="results"><div>{A}{PA}</div><div role="banner">Delivery from {price(5)}</div></div>', [("AAA", 11.0)]),
    ("fix article card nested title and split price",
     f'<article class="product-card"><div><h2>{A}</h2></div>{split(11, 25)}</article>', [("AAA", 11.25)]),
    # recheck 3 (#374 2a865d0)
    ("rc3 unmarked col-6 title div + sibling price div x2", col6("AAA", 11) + col6("BBB", 22), [("AAA", 11.0), ("BBB", 22.0)]),
    ("rc3 sale price with struck was price",
     item(A + '<span class="was-price"><s>$99.00</s></span>' + price(89)) + item(B + PB), [("AAA", 89.0), ("BBB", 22.0)]),
    ("rc3 ul.results > li split dollar/cents",
     f'<ul class="results"><li>{A}{split(11, 99)}</li><li>{B}{split(22, 99)}</li></ul>', [("AAA", 11.99), ("BBB", 22.99)]),
    ("rc3 article.product-card > header > a + body price", article_header("AAA", 11) + article_header("BBB", 22),
     [("AAA", 11.0), ("BBB", 22.0)]),
    ("rc3 info banner div inside the card stays excluded",
     f'<div class="item">{A}<div class="banner">Deal {price(11)}</div></div>', [("AAA", None)]),
    ("rc3 truncated page ending in </div", item(A + PA) + '<div class="item">' + B + '</div', [("AAA", 11.0), ("BBB", None)]),
    # this round: neighbours of the per-card container walk
    ("col-6 wrapped in a row", '<div class="row">' + col6("AAA", 11) + col6("BBB", 22) + '</div>', [("AAA", 11.0), ("BBB", 22.0)]),
    ("col-6 with price div before title div",
     '<div class="col-6"><div class="price">' + PA + '</div><div class="title">' + A + '</div></div>'
     '<div class="col-6"><div class="price">' + PB + '</div><div class="title">' + B + '</div></div>',
     [("AAA", 11.0), ("BBB", 22.0)]),
    ("deep unmarked card body/footer split",
     ''.join(f'<div class="col"><div class="card-body"><div class="title">{link(c)}</div></div>'
             f'<div class="card-footer">{price(p)}</div></div>' for c, p in (("AAA", 11), ("BBB", 22))),
     [("AAA", 11.0), ("BBB", 22.0)]),
    ("article card with price in its footer",
     ''.join(f'<article class="product-card"><header>{link(c)}</header><footer>{price(p)}</footer></article>'
             for c, p in (("AAA", 11), ("BBB", 22))), [("AAA", 11.0), ("BBB", 22.0)]),
    ("unclassed article with header title and body price",
     ''.join(f'<article><header><h3>{link(c)}</h3></header>{price(p)}</article>' for c, p in (("AAA", 11), ("BBB", 22))),
     [("AAA", 11.0), ("BBB", 22.0)]),
    ("li cards with sibling title/price divs",
     '<ul>' + ''.join(f'<li><div class="t">{link(c)}</div><div class="p">{split(p, "00")}</div></li>'
                      for c, p in (("AAA", 11), ("BBB", 22))) + '</ul>', [("AAA", 11.0), ("BBB", 22.0)]),
    ("unpriced col-6 next to priced col-6",
     '<div class="col-6"><div class="title">' + A + '</div><div class="price"></div></div>' + col6("BBB", 22),
     [("AAA", None), ("BBB", 22.0)]),
    ("lone unmarked title div beside a delivery aside in a wrapper",
     f'<div class="wrap"><div class="title">{A}</div>{ASIDE}</div>', [("AAA", None)]),
    ("lone col-6 beside a banner-class price",
     f'<div class="results">{col6("AAA", 11)}<div class="banner">{price(5)}</div></div>', [("AAA", 11.0)]),
    ("PB Tech-like js-product-card grid",
     '<div class="row">' + pbtech_like("AAA", "USB-C Cable 1m", 11) + pbtech_like("BBB", "USB-C Cable 2m", 22) + '</div>',
     [("AAA", 11.0), ("BBB", 22.0)]),
    ("card inside page header keeps its own price",
     f'<header><div class="item">{A}{PA}</div></header>' + item(B + PB), [("AAA", 11.0), ("BBB", 22.0)]),
    ("title inside a spec list within the card",
     ''.join(f'<div class="c"><ul class="specs"><li>{link(c)}</li><li>1m</li></ul>{price(p)}</div>' for c, p in (("AAA", 11), ("BBB", 22))),
     [("AAA", 11.0), ("BBB", 22.0)]),
    ("price only in nav inside card is excluded", item(A + f'<nav>{PA}</nav>'), [("AAA", None)]),
    # recheck 4 fresh probes (#374 f480be1)
    ("rc4 three unmarked columns in a grid, middle unpriced",
     '<div class="row">' + col6("AAA", 19.99) + '<div class="col-6"><div class="title">' + B + '</div></div>'
     + col6("CCC", 29.50) + '</div>', [("AAA", 19.99), ("BBB", None), ("CCC", 29.5)]),
    ("rc4 crossed-out was price and sale price both full-price spans in ginc",
     item(A + '<div class="ginc"><span class="full-price was-price"><s>$39.99</s></span>'
          '<span class="full-price">$19.99</span></div>'), [("AAA", 19.99)]),
    ("rc4 unpriced card beside an aside delivery price",
     '<div class="row"><div class="col-md-8"><article class="col-md-4"><header><h2>' + C + '</h2></header>'
     '<footer><span>Contact us for pricing</span></footer></article></div>' + ASIDE + '</div>', [("CCC", None)]),
    ("rc4 unpriced card beside a delivery promo in a plain div",
     '<main><div class="row"><div class="col-md-8"><article class="col-md-4">'
     '<header><h2><a data-product-code="CCC" href="/product/CCC">USB-C Dock</a></h2></header>'
     '<footer><span>Contact us for pricing</span></footer></article></div>'
     '<div class="search-cross-sell"><h2>Delivery offers</h2><div class="ginc"><span class="full-price">$5.00</span></div>'
     '</div></div></main>', [("CCC", None)]),
    ("rc4 recommended product link in an aside inside a marked card",
     '<article class="product-card"><header><h2>' + link("AAA", "USB-C Dock") + '</h2></header>' + price(19.99)
     + '<aside><h3>Recommended</h3>' + link("REC", "Recommended Cable") + price(9.99) + '</aside></article>',
     [("AAA", 19.99)]),
    # this round: neighbours of the promo, was-price and aside-link fixes
    ("div-only unpriced card beside a headed promo block",
     '<div class="row"><div class="col-md-8"><div class="col-md-4"><h2>' + C + '</h2><span>Contact us</span></div></div>'
     '<div class="offers-panel"><h3>Delivery offers</h3>' + price(5) + '</div></div>', [("CCC", None)]),
    ("div-only unpriced card beside an unheaded cross-sell class block",
     '<div class="wrap"><div class="t">' + C + '</div><div class="cross-sell">' + price(5) + '</div></div>', [("CCC", None)]),
    ("was price wrapped in del inside ginc",
     item(A + '<div class="ginc"><del><span class="full-price">$49.00</span></del><span class="full-price">$29.00</span></div>'),
     [("AAA", 29.0)]),
    ("old-price class before sale price outside ginc",
     item(A + '<span class="full-price old-price">$15.00</span><span class="full-price">$12.00</span>'), [("AAA", 12.0)]),
    ("line-through style was price then split sale price",
     item(A + '<span class="full-price" style="text-decoration: line-through">$9.00</span>' + split(7, 50)), [("AAA", 7.5)]),
    ("only a struck was price gives no current price",
     item(A + '<div class="ginc"><s><span class="full-price">$39.99</span></s></div>'), [("AAA", None)]),
    ("recommendation aside outside cards is not a result",
     '<main>' + item(A + PA) + '<aside><h3>You may also like</h3>' + link("REC", "Recommended Cable") + price(9) + '</aside></main>',
     [("AAA", 11.0)]),
    ("unmarked col-6 with its own plain price block stays priced",
     '<div class="col-6"><div class="title">' + A + '</div><div class="price">' + PA + '</div></div>', [("AAA", 11.0)]),
    # recheck 5 (#374 b97ce01): "regular" is the current price, not a was price
    ("rc5 regular-price wrapper holds the current price",
     item('<a data-product-code="CABL100" href="/product/CABL100">USB-C Cable 1m</a>'
          '<div class="regular-price"><div class="ginc"><span class="full-price">$19.99</span></div></div>'),
     [("CABL100", 19.99)]),
    ("rc5 was-price wrapper still skipped beside a regular-price",
     item(A + '<div class="was-price"><div class="ginc"><span class="full-price">$29.99</span></div></div>'
          '<div class="regular-price"><div class="ginc"><span class="full-price">$19.99</span></div></div>'),
     [("AAA", 19.99)]),
    ("rc5 regular-price wrapper with only a struck amount gives no price",
     item(A + '<div class="regular-price"><div class="ginc"><span class="full-price"><s>$29.99</s></span></div></div>'),
     [("AAA", None)]),
    ("rc5 strike nested inside an unmarked full-price span before the sale price",
     item(A + '<span class="full-price"><s>$39.99</s></span><span class="full-price">$19.99</span>'), [("AAA", 19.99)]),
    # recheck 6 (#374 0a94cdf): an explicit sale price beats the regular price on the same card
    ("rc6 separate regular and sale prices return the sale price",
     '<div class="item">\n  <a data-product-code="CABL100" href="/product/CABL100">USB-C Cable 1m</a>\n'
     '  <div class="regular-price">\n    <div class="ginc price-display">Regular price <span class="full-price">$39.99</span></div>\n  </div>\n'
     '  <div class="sale-price">\n    <div class="ginc">Sale price <span class="full-price">$19.99</span></div>\n  </div>\n</div>',
     [("CABL100", 19.99)]),
    ("rc6 sale price listed before the regular price still wins",
     item(A + '<div class="sale-price"><div class="ginc"><span class="full-price">$19.99</span></div></div>'
          '<div class="regular-price"><div class="ginc"><span class="full-price">$39.99</span></div></div>'),
     [("AAA", 19.99)]),
    # recheck 7 (#374 1000394): a sale slot without a usable GST-inclusive amount
    # never hides the regular price; a real sale price still wins.
    *[(f"rc7 {name}", item(A + body), [("AAA", want)]) for name, body, want in [
        ("dash sale slot after regular", REG + slot("sale-price", "\u2014"), 39.99),
        ("ex-GST sale NZ$34.77 in price-ex-gst/gex", REG + slot("price-ex-gst", "NZ$34.77", "gex"), 39.99),
        ("ex-GST sale $34.77 in price-ex-gst/gex", REG + slot("price-ex-gst", "$34.77", "gex"), 39.99),
        ("regular plus sale $19.99", REG + slot("sale-price", "$19.99"), 19.99),
        ("sole regular price", REG, 39.99),
        ("plain ginc price", price(39.99), 39.99),
        ("sale before regular", slot("sale-price", "$19.99") + REG, 19.99),
        ("dash sale slot before regular", slot("sale-price", "\u2014") + REG, 39.99),
        ("sale slot 'Call for price'", REG + slot("sale-price", "Call for price"), 39.99),
        ("empty sale slot", REG + slot("sale-price", ""), 39.99),
        ("sale $19.99 outside ginc beats ginc regular",
         REG + '<div class="sale-price"><span class="full-price">$19.99</span></div>', 19.99),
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
