#!/usr/bin/env python3
"""Deterministic repository contract test and Odoo HTML fixture checks for babycity-nz."""
from __future__ import annotations

import http.client
import importlib.util
import json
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


_FIXTURE_CART = '<button id="add_to_cart" class="product-add-to-cart btn btn-primary-soft" aria-disabled="false">Add to Cart</button>'


def _fixture_cart(cart_html: str):
    import json

    html = (FIXTURES / "product-detail.html").read_text(encoding="utf-8")
    assert _FIXTURE_CART in html
    rc, out, err = _run_cli(["product", "probe-cot-1", "--json"], html.replace(_FIXTURE_CART, cart_html).encode())
    if "Traceback" in err:
        return ("traceback", err)
    return (rc, json.loads(out)["product"]["available_online"] if rc == 0 else None)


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
        # recheck fixA (#427 5be8d1f): inherited fieldset state and duplicated cart IDs
        ("RA1 pinned fixture: disabled fieldset wraps the main cart button (CLI)", lambda: (lambda r: (r[0], json.loads(r[1])["product"]["available_online"] if r[0] == 0 else None))(_run_cli(["product", "probe-cot-1", "--json"], (FIXTURES / "product-detail.html").read_text(encoding="utf-8").replace(
            '<button id="add_to_cart" class="product-add-to-cart btn btn-primary-soft" aria-disabled="false">Add to Cart</button>',
            '<fieldset disabled><button id="add_to_cart">Add to Cart</button></fieldset>').encode())), (0, False)),
        ("RA2 hidden desktop cart then visible enabled mobile cart, both #add_to_cart", lambda: _available(_product_page('<button id="add_to_cart" class="btn d-none">Add to Cart</button><button id="add_to_cart" class="btn">Add to Cart</button>')), True),
        ("RA3 unrelated disabled fieldset next to an enabled main button", lambda: _available(_product_page('<fieldset disabled><input name="gift_note"/></fieldset><button id="add_to_cart" class="btn">Add to Cart</button>')), True),
        # final9 (#427 e4f6aef): only rendered #add_to_cart copies count; first-legend exemption
        ('RB1 exact repro: disabled main cart + duplicate #add_to_cart in <div hidden> (CLI)', lambda: _fixture_cart('<button id="add_to_cart" class="btn" disabled>Add to Cart</button><div hidden><button id="add_to_cart" class="btn">Add to Cart</button></div>'), (0, False)),
        ('RB2 button in the first legend of a disabled fieldset stays enabled (CLI)', lambda: _fixture_cart('<fieldset disabled><legend><button id="add_to_cart" class="btn">Add to Cart</button></legend></fieldset>'), (0, True)),
        ('RB3 duplicate in display:none wrapper, main disabled (CLI)', lambda: _fixture_cart('<button id="add_to_cart" class="btn" disabled>Add to Cart</button><div style="display: none"><button id="add_to_cart" class="btn">Add to Cart</button></div>'), (0, False)),
        ('RB4 duplicate in d-none wrapper, main aria-disabled (CLI)', lambda: _fixture_cart('<a id="add_to_cart" class="btn" aria-disabled="true">Add to Cart</a><div class="d-none"><a id="add_to_cart" class="btn">Add to Cart</a></div>'), (0, False)),
        ('RB5 hidden disabled desktop wrapper + visible enabled mobile cart (CLI)', lambda: _fixture_cart('<div hidden><button id="add_to_cart" disabled>Add to Cart</button></div><button id="add_to_cart">Add to Cart</button>'), (0, True)),
        ('RB6 button in the second legend of a disabled fieldset (CLI)', lambda: _fixture_cart('<fieldset disabled><legend>Options</legend><legend><button id="add_to_cart">Add to Cart</button></legend></fieldset>'), (0, False)),
        ('RB7 legend nested in a div inside a disabled fieldset (CLI)', lambda: _fixture_cart('<fieldset disabled><div><legend><button id="add_to_cart">Add to Cart</button></legend></div></fieldset>'), (0, False)),
        ('RB8 responsive d-none d-md-block disabled cart + enabled hidden copy (CLI)', lambda: _fixture_cart('<div class="d-none d-md-block"><button id="add_to_cart" disabled>Add to Cart</button></div><div hidden><button id="add_to_cart">Add to Cart</button></div>'), (0, False)),
        ('RB9 only cart sits in a hidden wrapper (CLI)', lambda: _fixture_cart('<div hidden><button id="add_to_cart">Add to Cart</button></div>'), (0, False)),
        # Search pages (review S1-S5)
        ("S1 empty search, 'No results found for'", lambda: _search_rc_count(_search_page('<h3>No results</h3><p>No results found for "zzz".</p>')), (0, 0)),
        ("S2 empty search, stock Odoo 'No results for'", lambda: _search_rc_count(_search_page('<div class="text-center text-muted"><h3 class="mt8">No results</h3><p>No results for "<strong>zzz</strong>".</p></div>')), (0, 0)),
        ("S3 plain / OOS badge / enabled cart", lambda: (_search_avail(_search_page(_card(1, 11, "Plain", "49.95") + _card(2, 12, "Badge", "1,199.50", '<span class="badge">Out of Stock</span>') + _card(3, 13, "Cart", "5", '<a class="btn tp-add-to-cart-action" href="#">Add to Cart</a>'))), [cli.parse_search_page(_search_page(_card(2, 12, "Badge", "1,199.50")), 1)[0]["price_min"]]), ([None, False, True], [1199.5])),
        ("S4 card with disabled cart button", lambda: _search_avail(_search_page(_card(1, 11, "Cot", "49.95", '<button class="btn tp-add-to-cart-action" disabled>Add to Cart</button>'))), [False]),
        ("S5 title text 'Sold out sale bundle' is not a stock badge", lambda: _search_avail(_search_page(_card(1, 11, "Sold out sale bundle", "49.95"))), [None]),
        # Hostile / drifted inputs (review H1-H5)
        ("H1 access-denied page -> blocked (4)", lambda: _search_rc_count("<html><body><h1>Access Denied</h1></body></html>"), (4, None)),
        ("H2 drifted cards + footer 'No products found? Contact us'", lambda: _search_rc_count('<html><body><div id="products_grid"><div class="col product-item"><a href="/shop/x">X</a></div></div><footer>No products found? Contact us</footer></body></html>'), (6, None)),
        ("H3 non-UTF-8 bytes -> schema (6)", lambda: _run_cli(["search", "probe"], b"\xff\xfe<html>\x80")[0], 6),
        ("H4 product page missing price", lambda: _run_cli(["product", "probe-cot-1"], _product_page('<button id="add_to_cart">Add to Cart</button>', price=None).encode())[0], 6),
        ("H5 card price of 400 nines (inf)", lambda: _search_rc_count(_search_page(_card(1, 11, "Cot", "9" * 400))), (6, None)),
        # Nearby search inputs
        ("N4 empty wording only outside results container", lambda: _search_rc_count('<html><body><div id="products_grid"><p>Something changed</p></div><footer>No results found for anything</footer></body></html>'), (6, None)),
        ("N5 'No results for' inside grid that still holds a product-shaped input", lambda: _search_rc_count(_search_page('<p>No results for "x".</p><input name="product_id" value="9"/>')), (6, None)),
        ("N6 empty wording with no results container at all", lambda: _search_rc_count('<html><body><p>No results found for "zzz".</p></body></html>'), (6, None)),
    ]


class _FakeResponse:
    def __init__(self, body: bytes, final_url: str) -> None:
        self.body, self.final_url = body, final_url

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def geturl(self) -> str:
        return self.final_url

    def read(self, size: int = -1) -> bytes:
        return self.body if size < 0 else self.body[:size]


def _rc_via_opener(argv: list[str], behaviour) -> tuple[int, bool]:
    """Run the CLI with urllib's opener replaced; returns (exit code, stderr is traceback-free and non-empty)."""
    import contextlib
    import io

    class _Opener:
        def open(self, request, timeout=None):
            return behaviour(request)

    orig = cli.urllib.request.build_opener
    cli.urllib.request.build_opener = lambda *handlers: _Opener()
    out, err = io.StringIO(), io.StringIO()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = cli.main(argv)
    finally:
        cli.urllib.request.build_opener = orig
    text = err.getvalue()
    return rc, ("Traceback" not in text and (rc == 0 or text.startswith(cli.SKILL_NAME + ": ")))


def _http_error(code: int):
    import urllib.error

    def behaviour(request):
        raise urllib.error.HTTPError(request.full_url, code, "err", {}, None)
    return behaviour


def _raise(exc: BaseException):
    def behaviour(request):
        raise exc
    return behaviour


def _respond(body: bytes, final_url: str | None = None):
    return lambda request: _FakeResponse(body, final_url or request.full_url)


def _exit_code_cases() -> list[tuple[str, Any, Any]]:
    import socket
    import urllib.error

    search = ["search", "cot", "--json"]
    product = ["product", "probe-cot-1", "--json"]
    return [
        ("X1 HTTP 403 -> blocked (4)", lambda: _rc_via_opener(search, _http_error(403)), (4, True)),
        ("X2 HTTP 429 -> blocked (4)", lambda: _rc_via_opener(product, _http_error(429)), (4, True)),
        ("X3 HTTP 503 -> transport (5)", lambda: _rc_via_opener(search, _http_error(503)), (5, True)),
        ("X4 HTTP 500 on stores -> transport (5)", lambda: _rc_via_opener(["stores", "--json"], _http_error(500)), (5, True)),
        ("X5 URLError -> transport (5)", lambda: _rc_via_opener(search, _raise(urllib.error.URLError("name resolution failed"))), (5, True)),
        ("X6 socket timeout -> transport (5)", lambda: _rc_via_opener(product, _raise(socket.timeout("timed out"))), (5, True)),
        ("X7 connection reset -> transport (5)", lambda: _rc_via_opener(search, _raise(ConnectionResetError("reset"))), (5, True)),
        ("X8 CAPTCHA challenge page on product -> blocked (4)", lambda: _rc_via_opener(product, _respond(b"<html><title>Just a moment...</title><div class='cf-challenge'>captcha</div></html>")), (4, True)),
        ("X9 off-site final URL -> blocked (4)", lambda: _rc_via_opener(search, _respond(b"<html></html>", "https://challenge.example/")), (4, True)),
        ("X10 drifted product page -> schema (6)", lambda: _rc_via_opener(product, _respond(b"<html><body><h1>Probe Cot</h1></body></html>")), (6, True)),
        ("X11 oversized response -> schema (6)", lambda: _rc_via_opener(search, _respond(b"x" * (cli.MAX_RESPONSE_BYTES + 2))), (6, True)),
        ("X12 non-UTF-8 store page -> schema (6)", lambda: _rc_via_opener(["stores", "--json"], _respond(b"\xff\xfe\x80")), (6, True)),
        # Neighbouring valid / input paths keep their codes
        ("X13 HTTP 404 product -> not found (1)", lambda: _rc_via_opener(product, _http_error(404)), (1, True)),
        ("X14 foreign product URL -> input error (1)", lambda: _rc_via_opener(["product", "https://evil.example/shop/x", "--json"], _http_error(500)), (1, True)),
        ("X15 valid product titled 'Access Denied Cot' still succeeds (0)", lambda: _rc_via_opener(product, _respond(_product_page('<button id="add_to_cart">Add to Cart</button>').replace("Probe Cot", "Access Denied Cot").encode())), (0, True)),
        ("X16 valid empty search still succeeds (0)", lambda: _rc_via_opener(search, _respond(_search_page('<h3>No results</h3><p>No results for "<strong>cot</strong>".</p>').encode())), (0, True)),
    ]


def regression_checks() -> list[str]:
    failures = []
    for name, probe, expected in _cases() + _exit_code_cases():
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
        print("regression failures (%d/%d):" % (len(_failures), len(_cases()) + len(_exit_code_cases())), *_failures, sep="\n  ", file=sys.stderr)
        raise SystemExit(1)
    raise SystemExit(run_contract_test(SKILL))
