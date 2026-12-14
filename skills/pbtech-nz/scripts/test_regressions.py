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


if __name__ == "__main__":
    result = unittest.TextTestRunner(verbosity=1).run(unittest.defaultTestLoader.loadTestsFromTestCase(CardPriceRegressionTable))
    raise SystemExit(0 if result.wasSuccessful() else 1)
