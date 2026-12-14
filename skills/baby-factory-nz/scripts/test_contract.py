#!/usr/bin/env python3
"""Deterministic repository contract test and product JSON-LD fixture checks for this skill."""
import contextlib
import http.client
import importlib.util
import io
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402

spec = importlib.util.spec_from_file_location("baby_factory_cli", Path(__file__).with_name("cli.py"))
assert spec and spec.loader
cli = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cli)


def fixture_checks() -> None:
    markup = (SKILL / "tests" / "fixtures" / "product-group.html").read_text(encoding="utf-8")
    url = cli.BASE + "/fixture-dome-car-seat-9000001-jet"
    original = cli.fetch_text
    cli.fetch_text = lambda value, timeout=10: (markup, url)
    try:
        product, source_url = cli.get_product(url, 10)
    finally:
        cli.fetch_text = original
    assert source_url == url and product["source_url"] == url
    assert product["name"] == "Fixture Dome Car Seat" and product["brand"] == "Fixture Brand"
    assert product["sku"] == "9000001" and product["description"] == "Fixture & seat"
    assert product["image"] == "https://www.babyfactory.co.nz/content/products/fixture-jet.png"
    assert [offer["sku"] for offer in product["offers"]] == ["9000001|jet", "9000001|slate"]
    assert product["price"] == 249.5 and product["availability"] == "OutOfStock"
    print("[PASS] fixture ProductGroup JSON-LD flattens variant offers")

    empty_group = '<script type="application/ld+json">{"@type": "ProductGroup", "name": "No offers", "hasVariant": []}</script>'
    cli.fetch_text = lambda value, timeout=10: (empty_group, url)
    try:
        cli.get_product(url, 10)
    except cli.CliError as exc:
        assert "incomplete" in str(exc)
    else:
        raise AssertionError("ProductGroup without priced variants was accepted")
    finally:
        cli.fetch_text = original
    print("[PASS] ProductGroup without priced variants fails closed")

    # Human search output must not crash with TypeError when price is None.
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        cli.emit(
            {
                "command": "search",
                "query": "cot",
                "count": 1,
                "results": [{"name": "Unpriced Cot", "price": None, "source_url": None}],
            },
            json_output=False,
        )
    assert "Unpriced Cot" in out.getvalue() and "n/a" in out.getvalue()

    # Top-level JSON-LD arrays (and spaced type attribute) must parse.
    array_html = (
        '<script type = "application/ld+json">'
        '[{"@type": "WebPage"}, {"@type": "Product", "name": "Array Seat", "sku": "AS-1",'
        '"offers": {"@type": "Offer", "price": "199.99", "priceCurrency": "NZD"}}]'
        "</script>"
    )
    cli.fetch_text = lambda value, timeout=10: (array_html, url)
    try:
        parsed_arr, _ = cli.get_product(url, 10)
    finally:
        cli.fetch_text = original
    assert parsed_arr["name"] == "Array Seat" and parsed_arr["price"] == 199.99

    # Empty urlkey must yield source_url=None, not the homepage URL.
    no_key = cli.normalize_search_item({"productid": "1", "description": "Test", "stylecolour": {"urlkey": "", "variants": []}})
    assert no_key["source_url"] is None, no_key["source_url"]
    with_key = cli.normalize_search_item({"productid": "2", "description": "Test 2", "stylecolour": {"urlkey": "cot-123", "variants": []}})
    assert with_key["source_url"] == "https://www.babyfactory.co.nz/cot-123"

    # Stream / socket errors must map to CliError (never uncaught HTTPException/OSError).
    orig_build = cli.urllib.request.build_opener
    for exc_obj in (http.client.IncompleteRead(b"part"), ConnectionResetError("reset")):
        class _ErrOpener:
            def open(self, req, timeout=None, e=exc_obj):
                raise e

        cli.urllib.request.build_opener = lambda *h, o=_ErrOpener(): o
        try:
            cli.fetch_text(url, 10)
        except cli.CliError:
            pass
        else:
            raise AssertionError(f"{type(exc_obj).__name__} was not converted to CliError")
        finally:
            cli.urllib.request.build_opener = orig_build


if __name__ == "__main__":
    fixture_checks()
    raise SystemExit(run_contract_test(SKILL))
