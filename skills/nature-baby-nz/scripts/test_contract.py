#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import contextlib
import importlib.util
import io
import sys
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402

SKILL_DIR = Path(__file__).resolve().parents[1]


def _load_cli():
    cli_path = Path(__file__).resolve().parent / "cli.py"
    spec = importlib.util.spec_from_file_location("nature_baby_contract_cli", cli_path)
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
        return_value=(b"<html>ok</html>", "text/html", cli.BASE_URL + "/pages/store-details"),
    ) as mocked:
        body, final = cli.fetch(cli.BASE_URL + "/pages/store-details", 5, "text/html")
    assert body == b"<html>ok</html>" and final == cli.BASE_URL + "/pages/store-details"
    assert "www.naturebaby.co.nz" in mocked.call_args.kwargs.get("allowed_hosts", ())


def test_a_redirect_to_the_australian_shop_is_a_block() -> None:
    cli = _load_cli()
    refused = cli.nzfetch.FetchError("outbound URL host is not in the declared allowlist: 'www.naturebaby.com.au'")
    with mock.patch.object(cli.nzfetch, "fetch_bytes", side_effect=refused):
        try:
            cli.store_page(5)
        except cli.StorefrontError as exc:
            assert exc.code == 4 and "Australian shop" in str(exc), exc
        else:
            raise AssertionError("the redirect was accepted")


def test_human_emit_handles_none_price_max() -> None:
    cli = _load_cli()
    payload = {
        "count": 2,
        "query": "cot",
        "retrieved_at": "2026-12-14T00:00:00Z",
        "source_url": cli.BASE_URL + "/search/suggest.json?q=cot",
        "products": [
            {
                "title": "Organic Cot Sheet",
                "price_min": 49.95,
                "price_max": None,
                "available_online": True,
                "url": cli.BASE_URL + "/products/organic-cot-sheet",
            },
            {
                "title": "Wool Blanket",
                "price_min": 80.0,
                "price_max": 120.0,
                "available_online": True,
                "url": cli.BASE_URL + "/products/wool-blanket",
            },
        ],
    }
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        cli.emit(payload, json_output=False)
    out = buf.getvalue()
    assert "NZ$49.95" in out, f"missing price for None price_max:\n{out}"
    assert "NZ$80.00–120.00" in out, f"missing range price:\n{out}"


def test_skill_md_allowed_domains_scoped_to_naturebaby() -> None:
    text = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    domains_line = next((line for line in text.splitlines() if "thecolab.allowed_domains:" in line), "")
    for unrelated in ("babycity", "dimples", "babyonthemove"):
        assert unrelated not in domains_line, f"unrelated retailer {unrelated!r} leaked in SKILL.md: {domains_line!r}"
    assert "www.naturebaby.co.nz" in domains_line


if __name__ == "__main__":
    rc = run_contract_test(SKILL_DIR)
    if rc != 0:
        raise SystemExit(rc)
    test_uses_nzfetch()
    test_a_redirect_to_the_australian_shop_is_a_block()
    test_human_emit_handles_none_price_max()
    test_skill_md_allowed_domains_scoped_to_naturebaby()
    print("[PASS] contract nature-baby-nz nzfetch, None price_max human output, and allowed_domains")
    raise SystemExit(0)
