#!/usr/bin/env python3
"""Deterministic repository contract test for petstock-nz."""
from __future__ import annotations

import contextlib
import http.client
import importlib.util
import io
import json
import sys
import urllib.request
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import audit_skill  # noqa: E402
import nzfetch  # noqa: E402


def _load_cli():
    cli_path = SKILL_DIR / "scripts" / "cli.py"
    spec = importlib.util.spec_from_file_location("petstock_nz_cli_contract", cli_path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _run_parser_contracts() -> tuple[int, list[str]]:
    cli = _load_cli()
    assertions = 0
    errors: list[str] = []

    def check(cond: bool, msg: str) -> None:
        nonlocal assertions
        assertions += 1
        if not cond:
            errors.append(msg)

    # 1. request_bytes must route through lib/nzfetch.py with no custom bot User-Agent
    captured_calls: list[tuple[tuple, dict]] = []
    orig_fetch_bytes = nzfetch.fetch_bytes

    def fake_fetch_bytes(*args, **kwargs):
        captured_calls.append((args, kwargs))
        return b"<html>ok</html>", "text/html", args[0]

    nzfetch.fetch_bytes = fake_fetch_bytes
    try:
        try:
            body, final_url = cli.request_bytes(cli.BASE + "/products/demo-food", 10)
            check(body == b"<html>ok</html>" and final_url == cli.BASE + "/products/demo-food",
                  "request_bytes did not return nzfetch.fetch_bytes response")
        except Exception as exc:
            check(False, f"request_bytes failed with mocked nzfetch.fetch_bytes: {type(exc).__name__}: {exc}")
    finally:
        nzfetch.fetch_bytes = orig_fetch_bytes

    check(len(captured_calls) == 1, f"request_bytes must call nzfetch.fetch_bytes (called {len(captured_calls)} times)")
    if captured_calls:
        _, kw = captured_calls[0]
        hdrs = kw.get("headers") or {}
        ua_override = next((v for k, v in hdrs.items() if k.lower() == "user-agent"), None)
        check(ua_override is None, f"request_bytes must not override User-Agent with custom UA: {ua_override!r}")
        check(set(kw.get("allowed_hosts") or ()) == {"petstock.co.nz", "www.petstock.co.nz"},
              f"request_bytes must pass storefront allowed_hosts, got {kw.get('allowed_hosts')!r}")
        check(kw.get("max_bytes") == cli.MAX_RESPONSE_BYTES,
              f"request_bytes must pass max_bytes={cli.MAX_RESPONSE_BYTES}, got {kw.get('max_bytes')!r}")
        check(kw.get("expect_json") is False,
              f"storefront request_bytes should pass expect_json=False, got {kw.get('expect_json')!r}")

    # 2. HTTPException / RateLimited / Blocked / FetchError must be caught as CliError
    orig_urlopen = urllib.request.urlopen
    orig_build_opener = urllib.request.build_opener

    class IncompleteOpener:
        def open(self, req, timeout=None):
            raise http.client.IncompleteRead(b"partial")

    urllib.request.urlopen = lambda req, **kw: (_ for _ in ()).throw(http.client.IncompleteRead(b"partial"))
    urllib.request.build_opener = lambda *handlers: IncompleteOpener()
    try:
        try:
            cli.request_bytes(cli.BASE + "/products/demo-food", 10)
            check(False, "request_bytes did not fail on http.client.IncompleteRead")
        except cli.CliError as exc:
            check("network error" in str(exc).lower(), f"IncompleteRead error not classified as network error: {exc}")
        except http.client.HTTPException as exc:
            check(False, f"request_bytes leaked uncaught HTTPException: {type(exc).__name__}: {exc}")
    finally:
        urllib.request.urlopen = orig_urlopen
        urllib.request.build_opener = orig_build_opener

    # 3. RateLimited and Blocked from nzfetch classify cleanly
    def raise_rate_limited(*args, **kwargs):
        raise nzfetch.RateLimited("429 limited", retry_after="30")

    def raise_blocked(*args, **kwargs):
        raise nzfetch.Blocked("403 blocked")

    nzfetch.fetch_bytes = raise_rate_limited
    try:
        try:
            cli.request_bytes(cli.BASE + "/products/demo-food", 10)
            check(False, "request_bytes did not raise CliError on RateLimited")
        except cli.CliError as exc:
            msg = str(exc).lower()
            check("network error" in msg and "rate_limited" in msg, f"unexpected RateLimited message: {exc}")
    finally:
        nzfetch.fetch_bytes = orig_fetch_bytes

    nzfetch.fetch_bytes = raise_blocked
    try:
        try:
            cli.request_bytes(cli.BASE + "/products/demo-food", 10)
            check(False, "request_bytes did not raise CliError on Blocked")
        except cli.CliError as exc:
            msg = str(exc).lower()
            check("network error" in msg and "blocked" in msg, f"unexpected Blocked message: {exc}")
    finally:
        nzfetch.fetch_bytes = orig_fetch_bytes

    # 4. Neighbouring valid inputs: Algolia search + single-offer and @graph JSON-LD product fetch
    raw_hit = {
        "objectID": "122731000059",
        "sku": "122731000059",
        "title": "Fixture Dog Food 2kg",
        "handle": "fixture-dog-food",
        "vendor": "FixtureBrand",
        "size": "2kg",
        "price": 66.49,
        "originalPrice": 70,
        "discountApplied": True,
        "stockAvailableOnline": True,
        "stockAvailable": True,
        "allowHomeDelivery": True,
        "allowClickAndCollect": True,
        "subscriptionAvailable": True,
        "subscriptionPrice": 59.84,
        "loyalties": [{"loyaltyPromoCode": "PETCASH", "isEarning": False, "isRedeeming": True, "rate": 0}],
        "edr": {"edrPoints": "66", "sellingPlanEdrPoints": "60"},
    }
    search_payload = json.dumps({"results": [{"hits": [raw_hit], "nbHits": 1, "nbPages": 1}]}).encode()
    graph_html = (
        '<script type="application/ld+json">'
        '{"@graph":[{"@type":"WebPage","name":"Ignored"},{"@type":"Product","name":"Fixture Dog Food",'
        '"brand":{"@type":"Brand","name":"FixtureBrand"},'
        '"offers":{"price":"66.49","priceCurrency":"NZD","availability":"https://schema.org/InStock",'
        '"url":"https://www.petstock.co.nz/products/fixture-dog-food-variant-122731000059"}}]}'
        "</script>"
    ).encode()

    algolia_calls: list[dict] = []

    def fake_fetch_all(url, **kwargs):
        if url == cli.ALGOLIA_URL:
            algolia_calls.append(kwargs)
            return search_payload, "application/json", url
        return graph_html, "text/html", url

    nzfetch.fetch_bytes = fake_fetch_all
    try:
        res = cli.search("dog food", 5, 2, 10)
        check(res["page"] == 2 and res["count"] == 1 and res["results"][0]["sku"] == "122731000059",
              f"valid search failed: {res}")
        if algolia_calls:
            check(set(algolia_calls[0].get("allowed_hosts") or ()) == {cli.ALGOLIA_HOST},
                  f"algolia_queries must pass ALGOLIA_HOST allowlist: {algolia_calls[0].get('allowed_hosts')!r}")
            check(algolia_calls[0].get("expect_json") is True,
                  f"algolia_queries must pass expect_json=True: {algolia_calls[0].get('expect_json')!r}")
        detail = cli.product_detail("fixture-dog-food", 10)
        check(detail["product"]["name"] == "Fixture Dog Food" and len(detail["product"]["variants"]) == 1,
              f"valid @graph single-offer product failed: {detail}")
    except Exception as exc:
        check(False, f"valid search/product flow failed: {type(exc).__name__}: {exc}")
    finally:
        nzfetch.fetch_bytes = orig_fetch_bytes

    # 5. Non-finite JSON must fail closed in emit()
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            cli.emit({"command": "search", "bad": float("nan")}, True)
        check(False, "emit(..., as_json=True) allowed NaN instead of failing closed")
    except ValueError:
        check(True, "emit rejects NaN")

    # 6. SKILL.md documents search --page
    skill_md = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    check("--page" in skill_md, "SKILL.md does not document search --page")

    return assertions, errors


def main() -> int:
    result = audit_skill(SKILL_DIR)
    extra_assertions, extra_errors = _run_parser_contracts()
    result["fixture_assertions"] = int(result.get("fixture_assertions", 0)) + extra_assertions
    result["checks"].append("parser_contract")
    result["errors"].extend(extra_errors)
    result["ok"] = not result["errors"]
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
