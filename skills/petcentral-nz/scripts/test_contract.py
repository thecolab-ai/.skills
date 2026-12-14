#!/usr/bin/env python3
"""Deterministic repository and parser contract test for petcentral-nz."""
from __future__ import annotations

import http.client
import io
import json
import sys
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from contract_test import audit_skill  # noqa: E402
import cli  # noqa: E402


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def run_parser_tests() -> None:
    # 1. Shopify /products/<handle>.js uses "type" and string "images" (often protocol-relative //cdn...).
    js_payload = {
        "id": 8585654075604,
        "title": "Happy Ride Booster Seat",
        "handle": "happyrideboosterseat",
        "vendor": "Petsafe",
        "type": "Dog/Housing & Travel/Travel Accessories",
        "tags": ["dog", "travel"],
        "available": True,
        "variants": [
            {"id": 1, "title": "Small", "sku": "S1", "available": False, "price": 16099},
            {"id": 2, "title": "Large", "sku": "L1", "available": True, "price": 33899},
        ],
        "images": [
            "//petcentral.co.nz/cdn/shop/files/a.png",
            "https://petcentral.co.nz/cdn/shop/files/b.png",
        ],
    }
    parsed_js = cli.product(js_payload)
    require(
        parsed_js["product_type"] == "Dog/Housing & Travel/Travel Accessories",
        f".js product_type dropped: {parsed_js['product_type']!r}",
    )
    require(
        parsed_js["images"] == ["https://petcentral.co.nz/cdn/shop/files/a.png", "https://petcentral.co.nz/cdn/shop/files/b.png"],
        f".js string images dropped or unnormalised: {parsed_js['images']!r}",
    )
    require(parsed_js["available"] is True, f"expected available=True, got {parsed_js['available']!r}")

    # 2. Shopify /products.json omits top-level "available" and may return dict images and string tags.
    catalogue_payload = {
        "id": 42,
        "title": "Dog Chew",
        "handle": "dog-chew",
        "vendor": "Acme",
        "product_type": "Dog/Treats",
        "tags": "dog, chew, natural",
        "variants": [
            {"id": 10, "title": "Small", "sku": "C1", "available": False, "price": "12.50"},
            {"id": 11, "title": "Large", "sku": "C2", "available": True, "price": "19.99"},
        ],
        "images": [{"src": "https://petcentral.co.nz/cdn/shop/files/chew.png"}],
    }
    parsed_cat = cli.product(catalogue_payload)
    require(parsed_cat["available"] is True, f"available not derived from variants: {parsed_cat['available']!r}")
    require(parsed_cat["tags"] == ["dog", "chew", "natural"], f"string tags not normalised: {parsed_cat['tags']!r}")
    require(parsed_cat["images"] == ["https://petcentral.co.nz/cdn/shop/files/chew.png"], f"dict images broken: {parsed_cat['images']!r}")

    # 3. Search matches string tags as well as list tags.
    with mock.patch.object(cli, "get", return_value=(json.dumps({"products": [catalogue_payload]}).encode(), cli.BASE + "/products.json")):
        found = cli.search("natural", 1, 10, 5)
    require(len(found["results"]) == 1 and found["results"][0]["handle"] == "dog-chew", f"search missed string tag: {found}")

    # 4. Fail-closed on malformed JSON shapes, non-UTF-8 bytes, and HTTPException.
    for bad_body in (b"[]", b'{"products": null}', b"\xff\xfe"):
        with mock.patch.object(cli, "get", return_value=(bad_body, cli.BASE + "/products.json")):
            failed = False
            try:
                cli.fetch_products(1, 5)
            except cli.CliError:
                failed = True
        require(failed, f"fetch_products failed to raise CliError for {bad_body!r}")

    for bad_body in (b"[]", b'{"collections": null}', b"\xff\xfe"):
        with mock.patch.object(cli, "get", return_value=(bad_body, cli.BASE + "/collections.json")):
            failed = False
            try:
                cli.collections(5)
            except cli.CliError:
                failed = True
        require(failed, f"collections failed to raise CliError for {bad_body!r}")

    with mock.patch.object(cli.urllib.request, "build_opener") as m_opener:
        m_opener.return_value.open.side_effect = http.client.IncompleteRead(b"partial")
        failed = False
        try:
            cli.get(cli.BASE + "/products.json", 5)
        except cli.CliError:
            failed = True
    require(failed, "HTTPException / IncompleteRead was not caught as CliError")

    # 5. Human output for collections must not display synthetic '$-' price.
    buf = io.StringIO()
    with redirect_stdout(buf):
        cli.emit({"source": "shopify-collections-json", "results": [{"title": "Dog Food", "url": cli.BASE + "/collections/dog-food"}]}, False)
    require("$-" not in buf.getvalue() and "Dog Food" in buf.getvalue(), f"bad collections human output: {buf.getvalue()!r}")

    # 6. Derived product availability across variants uses three-valued logic:
    #    any True -> True; all False -> False; otherwise (any unknown, no True) -> None.
    base_prod = {"id": 99, "title": "Mixed Avail", "handle": "mixed-avail"}
    mixed_unknown = cli.product({
        **base_prod,
        "variants": [
            {"id": 1, "price": "10.00", "available": False},
            {"id": 2, "price": "12.00"},
        ],
    })
    require(
        mixed_unknown["available"] is None,
        f"expected available=None for [False, None] variants, got {mixed_unknown['available']!r}",
    )
    all_sold_out = cli.product({
        **base_prod,
        "variants": [
            {"id": 1, "price": "10.00", "available": False},
            {"id": 2, "price": "12.00", "available": False},
        ],
    })
    require(
        all_sold_out["available"] is False,
        f"expected available=False for [False, False] variants, got {all_sold_out['available']!r}",
    )
    one_available_one_unknown = cli.product({
        **base_prod,
        "variants": [
            {"id": 1, "price": "10.00", "available": True},
            {"id": 2, "price": "12.00", "available": None},
        ],
    })
    require(
        one_available_one_unknown["available"] is True,
        f"expected available=True for [True, None] variants, got {one_available_one_unknown['available']!r}",
    )
    all_unknown = cli.product({
        **base_prod,
        "variants": [
            {"id": 1, "price": "10.00"},
            {"id": 2, "price": "12.00", "available": None},
        ],
    })
    require(
        all_unknown["available"] is None,
        f"expected available=None for [None, None] variants, got {all_unknown['available']!r}",
    )


def main() -> int:
    result = audit_skill(SKILL_DIR)
    try:
        run_parser_tests()
    except (AssertionError, Exception) as exc:
        result["ok"] = False
        result["errors"].append(f"parser contract failed: {type(exc).__name__}: {exc}")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
