#!/usr/bin/env python3
"""Deterministic repository contract test and parser fixture checks for bunnings."""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from unittest.mock import patch

SKILL = Path(__file__).resolve().parents[1]
FIXTURES = SKILL / "tests" / "fixtures"
REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402

spec = importlib.util.spec_from_file_location("bunnings_contract_cli", Path(__file__).with_name("cli.py"))
assert spec and spec.loader
cli = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = cli
spec.loader.exec_module(cli)


def assert_exits_nonzero(fn, label: str) -> None:
    try:
        fn()
    except SystemExit as exc:
        assert exc.code not in (0, None), f"{label}: expected non-zero exit, got {exc.code!r}"
        return
    except Exception as exc:  # noqa: BLE001
        raise AssertionError(f"{label}: expected SystemExit, got {type(exc).__name__}: {exc}") from exc
    raise AssertionError(f"{label}: expected SystemExit, but call succeeded")


def fixture_checks() -> None:
    cfg = cli.country_cfg("nz")
    search_raw = json.loads((FIXTURES / "coveo-search.json").read_text(encoding="utf-8"))
    stores_raw = json.loads((FIXTURES / "stores.json").read_text(encoding="utf-8"))

    # 1. next_data_from_text must handle multi-line __NEXT_DATA__ and reordered attributes
    multiline_html = (
        '<html><body><script type="application/json" id = "__NEXT_DATA__">\n'
        '{\n  "props": {\n    "pageProps": {"ok": true}\n  }\n}\n'
        "</script></body></html>"
    )
    parsed_next = cli.next_data_from_text(multiline_html, "https://www.bunnings.co.nz/campaign/redemption-offers")
    assert parsed_next["props"]["pageProps"]["ok"] is True

    # 2. product_ranges must not contain None entries
    detail = cli.parse_api_product_detail(
        {"code": "0715241", "name": "Fixture Drill"},
        {"value": 149.0, "currencyIso": "NZD"},
        {"inStorePickUpData": {"inStorePickUpAvailable": True}, "clickNCollectData": {"isClicknCollectAvailable": False}},
        [],
        cfg,
        "0715241",
    )
    assert detail["product_ranges"] == ["In-Store"], f"unexpected None in product_ranges: {detail['product_ranges']!r}"

    # 3. Valid search and stores fixtures parse
    with patch.object(cli, "api_json", return_value=search_raw):
        res = cli.search_products(cfg, "drill", limit=5)
    assert res["count"] == 1 and res["products"][0]["sku"] == "0715241"

    with patch.object(cli, "api_json", return_value=stores_raw):
        st = cli.stores(cfg, region="uppernorthisland", limit=5)
    assert st["count"] == 1 and st["stores"][0]["code"] == "9489"

    # 4. Schema-drifted / non-dict JSON must fail closed (never silent empty success)
    for bad in ([], None, {"unexpected": True}, {"results": "not-a-list"}):
        with patch.object(cli, "api_json", return_value=bad):
            assert_exits_nonzero(lambda: cli.search_products(cfg, "drill"), f"search_products bad {bad!r}")
            assert_exits_nonzero(lambda: cli.browse_category(cfg, "tools/drills"), f"browse_category bad {bad!r}")

    for bad_stores in ([], None, {"unexpected": True}, {"pointOfServices": "bad"}):
        with patch.object(cli, "api_json", return_value=bad_stores):
            assert_exits_nonzero(lambda: cli.stores(cfg), f"stores bad {bad_stores!r}")

    # 5. mint_guest_token must reject off-allowlist redirects (no arbitrary redirect following)
    class _EvilRedirectResp:
        headers = {"Location": "https://evil.invalid/steal-cookies"}

        def read(self):
            return b""

    with patch.object(cli, "open_no_redirect", return_value=_EvilRedirectResp()):
        assert_exits_nonzero(lambda: cli.mint_guest_token(cfg), "off-host redirect in mint_guest_token rejected")

    # 6. request_text / api_json must enforce allowed_hosts via nzfetch
    seen: list[dict] = []

    def fake_fetch_bytes(url, **kwargs):
        seen.append({"url": url, **kwargs})
        return b'{"results": []}', "application/json", url

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=fake_fetch_bytes), \
         patch.object(cli, "guest_token", return_value="fixture-token"):
        cli.api_json(cfg, "/_apis/v1/coveo/search", method="POST", body={"q": "drill"})
    assert len(seen) == 1
    assert "www.bunnings.co.nz" in (seen[0].get("allowed_hosts") or ())
    assert seen[0].get("expect_json") is True


if __name__ == "__main__":
    fixture_checks()
    raise SystemExit(run_contract_test(SKILL))
