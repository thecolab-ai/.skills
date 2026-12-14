#!/usr/bin/env python3
"""Deterministic repository contract test and Odoo HTML fixture checks for babycity-nz."""
from __future__ import annotations

import http.client
import importlib.util
import sys
from pathlib import Path
from typing import Any

SKILL = Path(__file__).resolve().parents[1]
FIXTURES = SKILL / "tests" / "fixtures"
REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402

spec = importlib.util.spec_from_file_location("babycity_contract_cli", Path(__file__).with_name("cli.py"))
assert spec and spec.loader
cli = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = cli
spec.loader.exec_module(cli)


def fixture_checks() -> None:
    # 1. Product detail: unrelated `disabled` nav button elsewhere in HTML must NOT mark product out of stock
    detail_html = (FIXTURES / "product-detail.html").read_text(encoding="utf-8")
    parsed_detail = cli.parse_product_page(detail_html, "fixture-travel-cot-456")
    assert parsed_detail["available"] is True, f"false out-of-stock due to unrelated disabled button: {parsed_detail}"
    assert parsed_detail["price"] == 299.0

    # A disabled Add-to-Cart button itself MUST mark product unavailable
    disabled_btn_html = detail_html.replace(
        '<button id="add_to_cart" class="product-add-to-cart btn btn-primary-soft" aria-disabled="false">Add to Cart</button>',
        '<button id="add_to_cart" class="product-add-to-cart btn btn-primary-soft disabled" disabled>Add to Cart</button>',
    )
    assert cli.parse_product_page(disabled_btn_html, "fixture-travel-cot-456")["available"] is False

    # 2. Search results: do not hardcode available=True; detect Out of Stock badge -> False, unknown -> None
    search_html = (FIXTURES / "search-results.html").read_text(encoding="utf-8")
    items = [cli.normalize_search(item) for item in cli.parse_search_page(search_html, 5)]
    assert len(items) == 2
    assert items[0]["handle"] == "fixture-travel-cot-456" and items[0]["available_online"] is None
    assert items[1]["handle"] == "fixture-sold-out-stroller-457" and items[1]["available_online"] is False
    assert items[1]["price_min"] == 1199.5

    # 3. Legitimate Odoo zero-result search must return [] (not fail as schema error)
    empty_html = (FIXTURES / "search-empty.html").read_text(encoding="utf-8")
    assert cli.parse_search_page(empty_html, 5) == []

    # Unrecognised / drifted HTML with no product cards and no Odoo empty-search marker still fails closed
    try:
        cli.parse_search_page("<html><body><h1>Unexpected error page</h1></body></html>", 5)
    except cli.StorefrontError:
        pass
    else:
        raise AssertionError("drifted HTML was accepted as zero results")

    # 4. Stream / socket errors must map to StorefrontError
    orig_build = cli.urllib.request.build_opener
    for exc_obj in (http.client.IncompleteRead(b"partial"), ConnectionResetError("reset")):
        class _ErrOpener:
            def open(self, req, timeout=None, e=exc_obj):
                raise e

        cli.urllib.request.build_opener = lambda *h, o=_ErrOpener(): o
        try:
            cli.fetch(cli.BASE_URL + "/shop", 10, "text/html")
        except cli.StorefrontError:
            pass
        else:
            raise AssertionError(f"{type(exc_obj).__name__} was not converted to StorefrontError")
        finally:
            cli.urllib.request.build_opener = orig_build


# --- Offline regression rows (Hawk review r2 #427 probe table + nearby inputs) ---------------

def _product_page(body: str, price: str = "299.00", main_open: str = '<section id="product_detail" class="oe_website_sale">', main_close: str = "</section>", extra: str = "") -> str:
    price_html = f'<span class="product-price"><span class="oe_currency_value">{price}</span></span>' if price is not None else ""
    return (
        '<!doctype html><html><head><link rel="canonical" href="https://www.babycity.co.nz/shop/probe-cot-1"/></head><body>'
        + main_open
        + '<div class="js_product js_main_product"><input type="hidden" name="product_id" value="1"/>'
        + '<input type="hidden" name="product_type" value="consu"/><h1 class="h3">Probe Cot</h1>'
        + price_html + body + "</div>" + main_close + extra + "</body></html>"
    )


_QTY_MINUS_DISABLED = '<a class="btn js_add_cart_json disabled" href="#"><i class="fa fa-minus"></i></a>'
_RELATED_CARD_ENABLED = (
    '<section class="s_dynamic_snippet"><div class="oe_product o_carousel_product_card">'
    '<a class="btn a-submit o_add_to_cart" href="#">Add to Cart</a></div></section>'
)


def _card(template_id: int, product_id: int, title: str, price: str, extra: str = "") -> str:
    return (
        f'<div class="col tp-product-item tp-product-item-grid-1" data-product-template-id="{template_id}">'
        f'<form class="h-100 bg-white" role="article"><input type="hidden" name="product_id" value="{product_id}"/>'
        f'<div class="tp-product-content">{extra}'
        f'<a class="tp-link-dark text-truncate d-block" itemprop="name" title="{title}" href="/shop/probe-{product_id}">{title}</a>'
        f'<div class="product_price"><span class="oe_currency_value">{price}</span></div></div></form></div>'
    )


def _search_page(inner: str, outside: str = "") -> str:
    return f'<html><body><div id="products_grid" class="oe_website_sale">{inner}</div>{outside}</body></html>'


def _run_cli(argv: list[str], body: bytes) -> tuple[int, str, str]:
    import contextlib
    import io

    orig = cli.fetch
    cli.fetch = lambda url, timeout, accept: (body, url)
    out, err = io.StringIO(), io.StringIO()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = cli.main(argv)
    finally:
        cli.fetch = orig
    return rc, out.getvalue(), err.getvalue()


def _available(html: str):
    return cli.parse_product_page(html, "probe-cot-1")["available"]


def _search_avail(html: str):
    return [cli.normalize_search(item)["available_online"] for item in cli.parse_search_page(html, 10)]


def _search_rc_count(html: str):
    import json

    rc, out, err = _run_cli(["search", "probe", "--json"], html.encode("utf-8"))
    if "Traceback" in err:
        return ("traceback", err)
    return (rc, json.loads(out)["count"] if rc == 0 else None)


def _cases() -> list[tuple[str, Any, Any]]:
    return [
        # Product page availability (review P1-P8)
        ("P1 enabled button + disabled qty-minus", lambda: _available(_product_page('<button id="add_to_cart" class="btn btn-primary">Add to Cart</button>' + _QTY_MINUS_DISABLED)), True),
        ("P2 Odoo 17 <a role=button id=add_to_cart> + disabled qty-minus", lambda: _available(_product_page(_QTY_MINUS_DISABLED + '<a role="button" id="add_to_cart" class="btn btn-primary js_check_product a-submit" href="#"><i class="fa fa-shopping-cart"></i> Add to cart</a>')), True),
        ("P3 #add_to_cart class disabled", lambda: _available(_product_page('<a role="button" id="add_to_cart" class="btn a-submit disabled" href="#">Add to Cart</a>')), False),
        ("P4 button disabled=disabled", lambda: _available(_product_page('<button id="add_to_cart" class="btn" disabled="disabled">Add to Cart</button>')), False),
        ("P5 no cart button + out-of-stock message", lambda: _available(_product_page('<div id="out_of_stock_message">Out of Stock</div>')), False),
        ("P6 OOS main + enabled related-product card", lambda: _available(_product_page('<a role="button" id="add_to_cart" class="btn a-submit disabled" disabled href="#">Add to Cart</a><div id="out_of_stock_message">Out of Stock</div>', extra=_RELATED_CARD_ENABLED)), False),
        ("P7 in stock + disabled nav Prev", lambda: _available(_product_page('<button id="add_to_cart" class="btn">Add to Cart</button>', extra='<nav><button class="btn disabled" disabled>Prev</button></nav>')), True),
        ("P8 variants + 1,299.00 price", lambda: (lambda d: (cli.normalize_detail(d)["variants"][0]["options"], d["price"]))(cli.parse_product_page(_product_page(
            '<input class="js_variant_change" checked="True" data-value-name="Charcoal"/><input class="js_variant_change" data-value-name="Grey"/>'
            '<input class="js_variant_change" checked="True" data-value-name="Large"/><button id="add_to_cart">Add to Cart</button>', price="1,299.00"), "probe-cot-1")), (["Charcoal", "Large"], 1299.0)),
        # Nearby product inputs
        ("N1 OOS main (no #add_to_cart) + enabled related card inside #product_detail", lambda: _available(_product_page('<a class="btn a-submit disabled" href="#">Add to Cart</a>' + _RELATED_CARD_ENABLED)), False),
        ("N2 OOS main + related card reusing id=add_to_cart (enabled)", lambda: _available(_product_page('<button id="add_to_cart" class="btn" disabled>Add to Cart</button>', extra='<div class="oe_product"><button id="add_to_cart" class="btn">Add to Cart</button></div>')), False),
        ("N3 in-stock main + disabled related-product card", lambda: _available(_product_page('<a id="add_to_cart" class="btn a-submit" href="#">Add to Cart</a>', extra='<div class="oe_product"><a class="btn o_add_to_cart disabled" href="#">Add to Cart</a></div>')), True),
        # Search pages (review S1-S5)
        ("S1 empty search, 'No results found for'", lambda: _search_rc_count(_search_page('<h3>No results</h3><p>No results found for "zzz".</p>')), (0, 0)),
        ("S2 empty search, stock Odoo 'No results for'", lambda: _search_rc_count(_search_page('<div class="text-center text-muted"><h3 class="mt8">No results</h3><p>No results for "<strong>zzz</strong>".</p></div>')), (0, 0)),
        ("S3 plain / OOS badge / enabled cart", lambda: (_search_avail(_search_page(_card(1, 11, "Plain", "49.95") + _card(2, 12, "Badge", "1,199.50", '<span class="badge">Out of Stock</span>') + _card(3, 13, "Cart", "5", '<a class="btn tp-add-to-cart-action" href="#">Add to Cart</a>'))), [cli.parse_search_page(_search_page(_card(2, 12, "Badge", "1,199.50")), 1)[0]["price_min"]]), ([None, False, True], [1199.5])),
        ("S4 card with disabled cart button", lambda: _search_avail(_search_page(_card(1, 11, "Cot", "49.95", '<button class="btn tp-add-to-cart-action" disabled>Add to Cart</button>'))), [False]),
        ("S5 title text 'Sold out sale bundle' is not a stock badge", lambda: _search_avail(_search_page(_card(1, 11, "Sold out sale bundle", "49.95"))), [None]),
        # Hostile / drifted inputs (review H1-H5)
        ("H1 access-denied page", lambda: _search_rc_count("<html><body><h1>Access Denied</h1></body></html>"), (1, None)),
        ("H2 drifted cards + footer 'No products found? Contact us'", lambda: _search_rc_count('<html><body><div id="products_grid"><div class="col product-item"><a href="/shop/x">X</a></div></div><footer>No products found? Contact us</footer></body></html>'), (1, None)),
        ("H3 non-UTF-8 bytes", lambda: _run_cli(["search", "probe"], b"\xff\xfe<html>\x80")[0], 1),
        ("H4 product page missing price", lambda: _run_cli(["product", "probe-cot-1"], _product_page('<button id="add_to_cart">Add to Cart</button>', price=None).encode())[0], 1),
        ("H5 card price of 400 nines (inf)", lambda: _search_rc_count(_search_page(_card(1, 11, "Cot", "9" * 400))), (1, None)),
        # Nearby search inputs
        ("N4 empty wording only outside results container", lambda: _search_rc_count('<html><body><div id="products_grid"><p>Something changed</p></div><footer>No results found for anything</footer></body></html>'), (1, None)),
        ("N5 'No results for' inside grid that still holds a product-shaped input", lambda: _search_rc_count(_search_page('<p>No results for "x".</p><input name="product_id" value="9"/>')), (1, None)),
        ("N6 empty wording with no results container at all", lambda: _search_rc_count('<html><body><p>No results found for "zzz".</p></body></html>'), (1, None)),
    ]


def regression_checks() -> list[str]:
    failures = []
    for name, probe, expected in _cases():
        try:
            got = probe()
        except Exception as exc:  # report, never crash the run
            got = f"{type(exc).__name__}: {exc}"
        if got != expected:
            failures.append(f"{name}: expected {expected!r}, got {got!r}")
    return failures


if __name__ == "__main__":
    fixture_checks()
    _failures = regression_checks()
    if _failures:
        print("regression failures (%d/%d):" % (len(_failures), len(_cases())), *_failures, sep="\n  ", file=sys.stderr)
        raise SystemExit(1)
    raise SystemExit(run_contract_test(SKILL))
