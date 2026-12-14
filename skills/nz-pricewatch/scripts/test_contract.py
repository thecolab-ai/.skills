#!/usr/bin/env python3
"""Deterministic repository contract and HTML/RSC fixture tests for nz-pricewatch."""
from __future__ import annotations

import datetime as dt
import io
import json
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = SKILL_DIR.parents[1]
FIXTURES = SKILL_DIR / "tests" / "fixtures"
sys.path.insert(0, str(REPO_ROOT / "lib"))
sys.path.insert(0, str(SKILL_DIR / "scripts"))

from contract_test import run_contract_test  # noqa: E402
import cli  # noqa: E402


def test_category_id_avoids_misrouting_and_preserves_explicit_tv_and_phone() -> None:
    # Misrouted queries must NOT be forced into TVs (107) or Phones (103).
    assert cli.category_id(None, "14 inch laptop") is None
    assert cli.category_id(None, "27 inch monitor") is None
    assert cli.category_id(None, "phone charger") is None
    assert cli.category_id(None, "iphone 15 case") is None
    assert cli.category_id(None, "galaxy tab s9") is None
    assert cli.category_id(None, "tv wall mount") is None

    # Neighbouring valid queries & explicit aliases still map cleanly.
    assert cli.category_id(None, "65 inch oled") == 107
    assert cli.category_id(None, "samsung qled tv") == 107
    assert cli.category_id(None, "iphone 15") == 103
    assert cli.category_id(None, "galaxy s25") == 103
    assert cli.category_id("laptops", "14 inch laptop") == 353
    assert cli.category_id("107", None) == 107


def test_product_high_price_history_single_fetch_and_naive_datetimes() -> None:
    fixture_html = (FIXTURES / "product_page.html").read_text(encoding="utf-8")
    calls: list[str] = []

    def fake_request(path_or_url: str, params=None, timeout: int = 30) -> str:
        calls.append(path_or_url)
        return fixture_html

    # Freeze 'now' so fixture dates 2026-12-01 (naive) and 2026-12-10Z (aware) are within 30 days.
    fixed_now = dt.datetime(2026, 12, 15, 0, 0, tzinfo=dt.timezone.utc)

    class FakeDatetime(dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return fixed_now.astimezone(tz) if tz is not None else fixed_now.replace(tzinfo=None)

    with mock.patch.object(cli, "request_text", side_effect=fake_request), \
            mock.patch.object(cli, "datetime", FakeDatetime):
        detail = cli.product_detail("15843963", days=30)
        assert detail["current_lowest_price"] == 1999.0, detail
        # Store C lacks price; highest price must still come from Store B (2299.0), NOT None.
        assert detail["current_highest_price"] == 2299.0, detail
        assert detail["price_spread"] == 300.0, detail
        assert detail["history_summary"]["history_points"] == 2, detail["history_summary"]
        assert detail["history_summary"]["direction"] == "down", detail["history_summary"]

        # cmd_history must fetch the product page ONCE, not twice, and handle naive ISO dates.
        calls.clear()
        out = io.StringIO()
        with redirect_stdout(out):
            cli.main(["history", "15843963", "--days", "30", "--json"])
        assert len(calls) == 1, f"expected 1 product fetch, got {len(calls)}: {calls}"
        payload = json.loads(out.getvalue())
        assert payload["count"] == 2, payload
        assert payload["summary"]["change_amount"] == -200.0, payload


def test_trending_fails_closed_when_all_product_fetches_fail_and_allowed_hosts() -> None:
    seed = {
        "products": [
            {"product_id": 111, "title": "TV 1", "product_url": "https://pricespy.co.nz/product.php?p=111"},
            {"product_id": 222, "title": "TV 2", "product_url": "https://pricespy.co.nz/product.php?p=222"},
        ]
    }
    err = io.StringIO()
    with mock.patch.object(cli, "search_products", return_value=seed), \
            mock.patch.object(cli, "product_detail", side_effect=SystemExit(4)), \
            redirect_stderr(err):
        try:
            cli.main(["trending", "--category", "tvs", "--limit", "2", "--json"])
            raise AssertionError("expected non-zero exit when all trending product fetches fail")
        except SystemExit as exc:
            assert exc.code == 4, exc.code

    captured: dict[str, object] = {}

    def fake_fetch(url: str, **kwargs):
        captured["kwargs"] = kwargs
        raise cli.nzfetch.Blocked("waf")

    with mock.patch.object(cli.nzfetch, "fetch_text", side_effect=fake_fetch), redirect_stderr(io.StringIO()):
        try:
            cli.request_text("/categories")
            raise AssertionError("expected SystemExit(4)")
        except SystemExit as exc:
            assert exc.code == 4, exc.code
    assert "pricespy.co.nz" in captured["kwargs"]["allowed_hosts"]  # type: ignore[index]


def main() -> int:
    rc = run_contract_test(SKILL_DIR)
    if rc != 0:
        return rc
    test_category_id_avoids_misrouting_and_preserves_explicit_tv_and_phone()
    test_product_high_price_history_single_fetch_and_naive_datetimes()
    test_trending_fails_closed_when_all_product_fetches_fail_and_allowed_hosts()
    print("[PASS] nz-pricewatch category, offer high-price, naive-dt history, single fetch, and trending fail-closed tests")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
