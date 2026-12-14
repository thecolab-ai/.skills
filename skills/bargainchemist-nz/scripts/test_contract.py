#!/usr/bin/env python3
"""Deterministic repository contract test and product fallback checks for this skill."""
import importlib.util
import json
import sys
from pathlib import Path
from unittest.mock import patch

SKILL = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402

spec = importlib.util.spec_from_file_location("bargainchemist_contract_cli", Path(__file__).with_name("cli.py"))
assert spec and spec.loader
cli = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = cli
spec.loader.exec_module(cli)


def fixture_checks() -> None:
    handle = "fixture-tablets"
    boost_item = {"handle": handle, "title": "Fixture Tablets", "variants": [{"id": 1, "price": "12.99", "available": True}]}

    def blocked_shopify(url, params=None, timeout=25):
        if url.endswith(".js"):
            raise cli.ApiError(f"network error calling {url}: blocked (HTTP 429)")
        return {"products": [boost_item], "total_product": 1}, "https://example.org/search"

    original = cli.request_json
    cli.request_json = blocked_shopify
    try:
        result = cli.product_detail(handle)
    finally:
        cli.request_json = original
    assert result["source"] == "boost-commerce-search" and result["product"]["handle"] == handle
    assert "HTTP 429" in result["fallback_reason"] and result["fallback"]
    print("[PASS] Boost fallback keeps the Shopify product JSON error")

    # 1. to_number() must not concatenate digits across text, drop minus signs, or accept NaN/Inf
    assert cli.to_number("2 for $10") is None, f"got {cli.to_number('2 for $10')!r}"
    assert cli.to_number("-5.00") is None, f"got {cli.to_number('-5.00')!r}"
    assert cli.to_number(-5.0) is None
    assert cli.to_number(float("nan")) is None
    assert cli.to_number(float("inf")) is None
    assert cli.to_number("$12.99") == 12.99
    assert cli.to_number("NZ$1,234.50") == 1234.5
    assert cli.to_number(1299, cents=True) == 12.99

    # 2. Valid saved Boost search fixture parses
    boost_fixture = json.loads((SKILL / "tests" / "fixtures" / "boost-search.json").read_text(encoding="utf-8"))
    cli.request_json = lambda url, params=None, timeout=25: (boost_fixture, url)
    try:
        search_res = cli.search_products("panadol", limit=5, page=1)
    finally:
        cli.request_json = original
    assert search_res["total_product"] == 1 and search_res["results"][0]["price_min"] == 6.99

    # 3. Schema-drifted / non-dict JSON must fail closed with ApiError (never silent empty success)
    for bad in ([], None, {"unexpected": True}, {"products": "not-a-list"}):
        cli.request_json = lambda url, params=None, timeout=25, b=bad: (b, url)
        try:
            try:
                cli.search_products("panadol", limit=5, page=1)
            except cli.ApiError:
                pass
            else:
                raise AssertionError(f"search_products accepted schema-drifted JSON: {bad!r}")
            try:
                cli.suggest_products("panadol", limit=5)
            except cli.ApiError:
                pass
            else:
                raise AssertionError(f"suggest_products accepted schema-drifted JSON: {bad!r}")
        finally:
            cli.request_json = original

    for bad_prod in ([], None, {"unexpected": True}):
        cli.request_json = lambda url, params=None, timeout=25, b=bad_prod: (b, url)
        try:
            try:
                cli.product_detail("fixture-tablets")
            except cli.ApiError:
                pass
            else:
                raise AssertionError(f"product_detail accepted schema-drifted JSON: {bad_prod!r}")
        finally:
            cli.request_json = original

    # 4. request_json must pass allowed_hosts and expect_json=True to nzfetch.fetch_bytes
    seen: list[dict] = []

    def fake_fetch_bytes(url, **kwargs):
        seen.append({"url": url, **kwargs})
        return b'{"products": []}', "application/json", url

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=fake_fetch_bytes):
        cli.request_json(cli.BOOST_SEARCH_BASE, {"q": "panadol"})
    assert len(seen) == 1
    assert set(seen[0].get("allowed_hosts") or ()) == {"services.mybcapps.com", "www.bargainchemist.co.nz"}
    assert seen[0].get("expect_json") is True


if __name__ == "__main__":
    fixture_checks()
    raise SystemExit(run_contract_test(SKILL))
