#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import importlib.util
import sys
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402


def _load_cli():
    cli_path = Path(__file__).resolve().parent / "cli.py"
    spec = importlib.util.spec_from_file_location("legacy_aquatics_contract_cli", cli_path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_uses_nzfetch() -> None:
    cli = _load_cli()
    assert hasattr(cli, "nzfetch"), "cli.py must import and use lib/nzfetch"
    with mock.patch.object(
        cli.nzfetch,
        "fetch_bytes",
        return_value=(b"<html>ok</html>", "text/html", cli.BASE + "/test"),
    ) as mocked:
        body, final = cli.get(cli.BASE + "/test", 5)
    assert body == "<html>ok</html>" and final == cli.BASE + "/test"
    assert "legacyaquatics.co.nz" in mocked.call_args.kwargs.get("allowed_hosts", ())


def test_detail_description_preserves_apostrophes_and_attr_order() -> None:
    cli = _load_cli()
    sample_html = (
        '<html><head>'
        '<meta content="NZ\'s best aquarium heater &amp; controller" name="description">'
        '</head><body><h1>Aquarium Heater</h1></body></html>'
    )
    with mock.patch.object(cli, "get", return_value=(sample_html, cli.BASE + "/product/heater/")):
        res = cli.detail(cli.BASE + "/product/heater/", 5)
    assert res["product"]["description"] == "NZ's best aquarium heater & controller", (
        f"description truncated or missing: {res['product']['description']!r}"
    )


def test_search_matches_hyphenated_multiword() -> None:
    cli = _load_cli()
    sample_html = (
        '<a href="/product/fish-heat-pack-40hr/">Fish Heat-Pack 40hr</a>'
        '<a href="/product/reptile-lamp/">Reptile Lamp</a>'
    )
    with mock.patch.object(cli, "get", return_value=(sample_html, cli.BASE + "/?s=heat+pack")):
        res = cli.search("heat pack", 1, 10, 5)
    urls = [r["url"] for r in res["results"]]
    assert cli.BASE + "/product/fish-heat-pack-40hr/" in urls, f"hyphenated product dropped: {res['results']}"
    assert cli.BASE + "/product/reptile-lamp/" not in urls


def test_product_price_handles_explicit_null_with_low_price() -> None:
    cli = _load_cli()
    sample_html = (
        '<script type="application/ld+json">'
        '{"@type":"Product","offers":{"@type":"AggregateOffer","price":null,"lowPrice":"19.95","priceCurrency":"NZD"}}'
        '</script>'
    )
    assert cli.product_price(sample_html) == (19.95, "NZ$19.95"), (
        f"explicit null price broke lowPrice fallback: {cli.product_price(sample_html)!r}"
    )


if __name__ == "__main__":
    rc = run_contract_test(Path(__file__).resolve().parents[1])
    if rc != 0:
        raise SystemExit(rc)
    test_uses_nzfetch()
    test_detail_description_preserves_apostrophes_and_attr_order()
    test_search_matches_hyphenated_multiword()
    test_product_price_handles_explicit_null_with_low_price()
    print("[PASS] contract legacy-aquatics-nz nzfetch, meta description, hyphenated search, and null price")
    raise SystemExit(0)
