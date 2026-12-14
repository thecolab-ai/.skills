#!/usr/bin/env python3
"""Deterministic repository contract test and parser fixture checks for chemistwarehouse-nz."""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
FIXTURES = SKILL / "tests" / "fixtures"
REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402
import nzfetch  # noqa: E402

spec = importlib.util.spec_from_file_location("chemistwarehouse_contract_cli", Path(__file__).with_name("cli.py"))
assert spec and spec.loader
cli = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = cli
spec.loader.exec_module(cli)


def assert_exits(fn, label: str, *, expected_code: int | None = None) -> SystemExit:
    err = io.StringIO()
    try:
        with contextlib.redirect_stderr(err):
            fn()
    except SystemExit as exc:
        assert exc.code != 0, f"{label}: expected non-zero exit"
        if expected_code is not None:
            assert exc.code == expected_code, f"{label}: expected exit code {expected_code}, got {exc.code!r}"
        return exc
    raise AssertionError(f"{label}: expected SystemExit")


def test_search_items_requires_items_section() -> None:
    for bad_universe, desc in (
        ({"name": "catalog01"}, "universe missing items-section"),
        ({"name": "catalog01", "items-section": None}, "universe with null items-section"),
        ({"name": "catalog01", "items-section": []}, "universe with list items-section"),
        ({"name": "catalog01", "items-section": {}}, "universe with empty items-section"),
        ({"name": "catalog01", "items-section": {"results": "bad"}}, "items-section with non-dict results"),
        ({"name": "catalog01", "items-section": {"items": []}}, "items-section with non-dict items"),
    ):
        payload = {"universes": {"universe": [bad_universe]}}
        assert_exits(
            lambda p=payload: cli.search_items(p),
            desc,
            expected_code=6,
        )

    zero_hits = {"universes": {"universe": [{"name": "catalog01", "items-section": {"results": {"total-items": 0}}}]}}
    assert cli.search_items(zero_hits) == (0, [])


def fixture_checks() -> None:
    # 1. request_json() uses default browser_headers (True) and allowed_hosts,
    #    and unwraps double-encoded JSON strings returned by /suggest.
    seen: list[dict] = []
    suggest_raw = (FIXTURES / "suggest-response.json").read_bytes()
    original_fetch = nzfetch.fetch_bytes

    def fake_fetch(url, **kwargs):
        seen.append({"url": url, **kwargs})
        return suggest_raw, "application/json", url

    nzfetch.fetch_bytes = fake_fetch
    try:
        payload, _url = cli.request_json("/suggest", {"identifier": "nz", "search": "panadol"})
    finally:
        nzfetch.fetch_bytes = original_fetch

    assert len(seen) == 1
    call = seen[0]
    assert call.get("browser_headers", True) is True, f"expected browser_headers=True (default), got {call}"
    allowed = call.get("allowed_hosts")
    assert allowed and "www.chemistwarehouse.co.nz" in allowed, f"missing allowed_hosts: {allowed!r}"
    assert isinstance(payload, dict) and "suggestionGroups" in payload, f"double-encoded suggest payload not unwrapped: {type(payload)}"

    keywords, categories, products = cli.parse_suggest_groups(payload, limit=5)
    assert keywords == [{"term": "panadol", "total": 20}]
    assert categories[0]["category_id"] == "258"
    assert products[0]["product_id"] == "145687" and products[0]["price"] == 12.99

    # 2. Nested Fredhopper search response fixture parses properly
    search_payload = json.loads((FIXTURES / "search-response.json").read_text(encoding="utf-8"))
    total, raw_items = cli.search_items(search_payload)
    assert total == 1 and len(raw_items) == 1
    norm = cli.normalize_product(raw_items[0], include_description=True)
    assert norm["product_id"] == "96405"
    assert norm["price"] == 19.99 and norm["rrp"] == 24.99
    assert norm["is_prescription"] is False
    assert norm["description"] == "High strength Vitamin C."
    assert norm["detail_url_params"] == "fh_secondid=96405&fh_location=%2f%2fcatalog01"

    # 3. Schema drift fails closed instead of returning silent empty success
    for bad in ([], {}, {"error": "upstream changed"}):
        assert_exits(lambda b=bad: cli.search_items(b), f"search_items bad schema {bad!r}", expected_code=6)
        assert_exits(lambda b=bad: cli.parse_suggest_groups(b, limit=5), f"parse_suggest_groups bad schema {bad!r}", expected_code=6)
    test_search_items_requires_items_section()

    # 4. product_id_from_ref rejects category/non-product URLs instead of scraping arbitrary digits
    assert cli.product_id_from_ref("96405") == "96405"
    assert cli.product_id_from_ref("https://www.chemistwarehouse.co.nz/buy/96405/vitamin-c") == "96405"
    assert_exits(
        lambda: cli.product_id_from_ref("https://www.chemistwarehouse.co.nz/shop-online/256/vitamins"),
        "category URL must not be mistaken for a product ID",
    )

    # 5. Non-finite floats/ints do not crash
    assert cli.to_float("nan") is None
    assert cli.to_float("inf") is None
    assert cli.to_int("inf") is None


if __name__ == "__main__":
    fixture_checks()
    raise SystemExit(run_contract_test(SKILL))
