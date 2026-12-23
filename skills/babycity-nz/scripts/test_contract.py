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
    # 1. Product detail fixture parses (availability keeps main's heuristic and is not asserted here)
    detail_html = (FIXTURES / "product-detail.html").read_text(encoding="utf-8")
    parsed_detail = cli.parse_product_page(detail_html, "fixture-travel-cot-456")
    assert parsed_detail["price"] == 299.0

    # 2. Search results: cards, handles and grouped prices parse
    search_html = (FIXTURES / "search-results.html").read_text(encoding="utf-8")
    items = [cli.normalize_search(item) for item in cli.parse_search_page(search_html, 5)]
    assert len(items) == 2
    assert items[0]["handle"] == "fixture-travel-cot-456"
    assert items[1]["handle"] == "fixture-sold-out-stroller-457"
    assert items[1]["price_min"] == 1199.5

    # 3. HTML with no product cards fails closed (main's search-page handling; schema exit 6)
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


def _search_rc_count(html: str):
    import json

    rc, out, err = _run_cli(["search", "probe", "--json"], html.encode("utf-8"))
    if "Traceback" in err:
        return ("traceback", err)
    return (rc, json.loads(out)["count"] if rc == 0 else None)


def _cases() -> list[tuple[str, Any, Any]]:
    return [
        # Product page parsing (availability uses main's heuristic and is not asserted)
        ("P8 variants + 1,299.00 price", lambda: (lambda d: (cli.normalize_detail(d)["variants"][0]["options"], d["price"]))(cli.parse_product_page(_product_page(
            '<input class="js_variant_change" checked="True" data-value-name="Charcoal"/><input class="js_variant_change" data-value-name="Grey"/>'
            '<input class="js_variant_change" checked="True" data-value-name="Large"/><button id="add_to_cart">Add to Cart</button>', price="1,299.00"), "probe-cot-1")), (["Charcoal", "Large"], 1299.0)),
        # Search pages (review S1-S5)
        ("S1 no product cards ('No results found for') -> schema (6), as main fails", lambda: _search_rc_count(_search_page('<h3>No results</h3><p>No results found for "zzz".</p>')), (6, None)),
        ("S2 no product cards (stock Odoo 'No results for') -> schema (6), as main fails", lambda: _search_rc_count(_search_page('<div class="text-center text-muted"><h3 class="mt8">No results</h3><p>No results for "<strong>zzz</strong>".</p></div>')), (6, None)),
        ("S4 unavailable grid with inert template 'No products found' -> schema (6)", lambda: _search_rc_count('<div id="products_grid"><h2>Search temporarily unavailable</h2><template><h3>No products found</h3></template></div>'), (6, None)),
        ("S5 message inside ~1,100 nested divs -> schema (6), no RecursionError", lambda: _search_rc_count('<div id="products_grid">' + "<div>" * 1100 + "<h3>No products found</h3>" + "</div>" * 1100 + "</div>"), (6, None)),
        ("S3 grouped card price 1,199.50", lambda: cli.parse_search_page(_search_page(_card(2, 12, "Badge", "1,199.50")), 1)[0]["price_min"], 1199.5),
        # Stock honesty (live pages, 2026-12-22): cards have no stock state, and every page footer has an "Add to Cart" bar
        ("A1 search card reports unknown stock, not available", lambda: cli.normalize_search(cli.parse_search_page(_search_page(_card(1, 11, "Cot", "9.00")), 1)[0])["available_online"], None),
        ("A2 footer bar alone is not availability", lambda: cli.parse_product_page(_product_page("", extra='<div class="tp-bottombar"><button class="product-add-to-cart btn">Add to Cart</button></div>'), "probe-cot-1")["available"], None),
        ("A4 no buy button is unknown stock on the product and its variants, not sold out", lambda: (lambda d: (d["available_online"], d["variants"][0]["available_online"]))(cli.normalize_detail(cli.parse_product_page(_product_page(""), "probe-cot-1"))), (None, None)),
        ("A3 main control counts, even beside an unrelated disabled button", lambda: cli.parse_product_page(_product_page('<button disabled>Previous</button><a id="add_to_cart" role="button" href="#">Add to Cart</a>'), "probe-cot-1")["available"], True),
        # A switched-off control was read as "available" (review of #514)
        ("A5 disabled main control is not available", lambda: [cli.parse_product_page(_product_page(tag + "Add to Cart</a>"), "probe-cot-1")["available"] for tag in (
            '<button id="add_to_cart" disabled>', '<button disabled="disabled" id="add_to_cart">', '<a id="add_to_cart" aria-disabled="true">', '<a class="btn disabled" id="add_to_cart" href="#">',
            '<a id="add_to_cart" aria-disabled="false">', '<a id="add_to_cart" class="btn js_check disabled-look" data-note="not disabled here">')], [False] * 4 + [True] * 2),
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
        ("X16 search page with no product cards -> schema (6)", lambda: _rc_via_opener(search, _respond(_search_page('<h3>No results</h3><p>No results for "<strong>cot</strong>".</p>').encode())), (6, True)),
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
