#!/usr/bin/env python3
"""Deterministic repository contract test and parser fixture checks for bookme-nz."""
from __future__ import annotations

import datetime as dt
import importlib.util
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
FIXTURES = SKILL / "tests" / "fixtures"
REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402
import nzfetch  # noqa: E402

spec = importlib.util.spec_from_file_location("bookme_contract_cli", Path(__file__).with_name("cli.py"))
assert spec and spec.loader
cli = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = cli
spec.loader.exec_module(cli)


def assert_exits(fn, label: str) -> SystemExit:
    try:
        fn()
    except SystemExit as exc:
        assert exc.code != 0, f"{label}: expected non-zero exit"
        return exc
    raise AssertionError(f"{label}: expected SystemExit")


def fixture_checks() -> None:
    # 1. price_line() must keep the current deal price when discounts/was-prices exist
    discounted = {"price": 49.0, "normal_price": 69.0, "discount_percent": 29.0, "saving": 20.0}
    line = cli.price_line(discounted)
    assert line.startswith("$49 ("), f"price_line dropped current price: {line!r}"
    assert "was $69" in line and "29% off" in line and "save $20" in line

    plain = {"price": 49.0}
    assert cli.price_line(plain) == "$49"

    # 2. Dining query must not hardcode a stale year
    params = cli.build_deal_params("auckland", None, classification="Dining", sort="discount", begin=0, end=25)
    expected_year = str(dt.date.today().year)
    assert params["restaurantDateYear"] == expected_year, f"expected {expected_year}, got {params['restaurantDateYear']!r}"
    # Verify dynamic computation by checking future year override if today is still 2026
    params_2027 = cli.build_deal_params("auckland", None, classification="Dining", sort="discount", begin=0, end=25, dining_year=2027)
    assert params_2027["restaurantDateYear"] == "2027"

    # 3. Detail HTML fixture parsing (schema, operator, price options, best option)
    detail_html = (FIXTURES / "deal-detail.html").read_text(encoding="utf-8")
    schema = cli.extract_schema(detail_html)
    assert schema["sku"] == "72602" and schema["name"] == "Fixture Harbour Kayak Tour"
    operator = cli.extract_operator(detail_html)
    assert operator == {
        "name": "Fixture Kayaks & Co",
        "url": "https://www.bookme.co.nz/things-to-do/auckland/operator/fixture-kayaks",
    }
    options = cli.extract_price_options(detail_html)
    assert len(options) == 2
    best = cli.best_price_option(options)
    assert best is not None and best["price"] == 49.0 and best["normal_price"] == 99.0 and best["allocation"] == 6

    # 4. float_match must not crash with ValueError on malformed decimals
    assert cli.float_match("'price': ...", r"'price':\s*([0-9.]+)") is None
    assert cli.float_match("'price': 1.2.3", r"'price':\s*([0-9.]+)") is None

    # 5. request_text() must reject off-allowlist external URLs (no SSRF) and use nzfetch
    seen_text: list[dict] = []
    original_fetch_text = nzfetch.fetch_text
    nzfetch.fetch_text = lambda url, **kwargs: (seen_text.append({"url": url, **kwargs}) or detail_html)
    try:
        got = cli.request_text("/things-to-do/auckland/activity/fixture/72602")
        assert "Fixture Harbour Kayak Tour" in got
        assert len(seen_text) == 1
        allowed = seen_text[0].get("allowed_hosts")
        assert allowed and "www.bookme.co.nz" in allowed, f"missing allowed_hosts: {allowed!r}"
    finally:
        nzfetch.fetch_text = original_fetch_text

    assert_exits(lambda: cli.request_text("https://evil.example/steal"), "off-host URL rejected in request_text")
    for bad_url in ("https://[invalid", "https://www.bookme.co.nz:badport/x"):
        exc = assert_exits(lambda u=bad_url: cli.request_text(u), f"malformed URL {bad_url!r} rejected in request_text")
        assert exc.code == 2, f"malformed URL {bad_url!r}: expected exit 2, got {exc.code!r}"

    # 6. detail_for_target fails closed when HTML has no deal data (blocked/redesigned page)
    original_req_text = cli.request_text
    cli.request_text = lambda url, timeout=25: "<html><body>Access denied</body></html>"
    try:
        assert_exits(
            lambda: cli.detail_for_target("https://www.bookme.co.nz/things-to-do/auckland/activity/x/72602"),
            "empty/blocked detail HTML must fail closed",
        )
    finally:
        cli.request_text = original_req_text

    # 7. fetch_deal_page fails closed on non-dict or schema-drifted JSON
    original_req_json = cli.request_json
    for bad in (None, [], {"unexpected": True}):
        cli.request_json = lambda path, params=None, timeout=25, payload=bad: payload
        try:
            assert_exits(
                lambda: cli.fetch_deal_page("auckland", None, classification="Activities", category=None, sort="discount", limit=5),
                f"bad getdeals payload {bad!r} must fail closed",
            )
        finally:
            cli.request_json = original_req_json


if __name__ == "__main__":
    fixture_checks()
    raise SystemExit(run_contract_test(SKILL))
