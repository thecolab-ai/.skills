#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import contextlib
import importlib.util
import io
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402


def _load_cli():
    cli_path = Path(__file__).resolve().parent / "cli.py"
    spec = importlib.util.spec_from_file_location("kmart_contract_cli", cli_path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_cmd_product_matches_p_prefixed_product_id() -> None:
    cli = _load_cli()
    fake_search = {
        "country": "nz",
        "source": "constructor.io",
        "query": "1234",
        "page": 1,
        "count": 1,
        "total_count": 1,
        "elapsed_ms": 1,
        "products": [
            {
                "sku": "5678",
                "product_id": "P_1234",
                "apn": "9341100001234",
                "name": "Synthetic Mug",
                "price": 4.0,
                "currency": "NZD",
            }
        ],
    }
    buf = io.StringIO()
    with mock.patch.object(cli, "constructor_search", return_value=fake_search), contextlib.redirect_stdout(buf):
        cli.cmd_product(SimpleNamespace(sku="1234", country="nz", json=True))
    out = json.loads(buf.getvalue())
    assert out["count"] == 1 and out["products"][0]["product_id"] == "P_1234", f"P_ SKU fallback broken: {out}"


def test_nz_stores_fails_closed_when_upstream_unavailable() -> None:
    cli = _load_cli()
    with mock.patch.object(cli.nzfetch, "fetch_text", side_effect=cli.nzfetch.Blocked("HTTP 403 blocked")):
        try:
            cli.parse_nz_store_locations(region="auckland", limit=2)
        except SystemExit as exc:
            assert exc.code == 4, f"expected exit 4 on blocked NZ stores, got {exc.code}"
        else:
            raise AssertionError("parse_nz_store_locations silently fell back to NZ_STORE_SEEDS")

    with mock.patch.object(cli.nzfetch, "fetch_text", return_value="<html>no next data</html>"):
        try:
            cli.parse_nz_store_locations(region="auckland", limit=2)
        except SystemExit as exc:
            assert exc.code == 6, f"expected exit 6 on missing __NEXT_DATA__, got {exc.code}"
        else:
            raise AssertionError("parse_nz_store_locations failed open on missing __NEXT_DATA__")


def test_request_json_uses_nzfetch_fetch_json() -> None:
    cli = _load_cli()
    with mock.patch.object(cli.nzfetch, "fetch_json", return_value={"ok": True}) as mocked:
        res = cli.request_json("https://ac.cnstrc.com/search/test")
    assert res == {"ok": True}
    assert mocked.called, "request_json must use nzfetch.fetch_json for JSON challenge detection"
    assert "ac.cnstrc.com" in mocked.call_args.kwargs.get("allowed_hosts", ())


if __name__ == "__main__":
    rc = run_contract_test(Path(__file__).resolve().parents[1])
    if rc != 0:
        raise SystemExit(rc)
    test_cmd_product_matches_p_prefixed_product_id()
    test_nz_stores_fails_closed_when_upstream_unavailable()
    test_request_json_uses_nzfetch_fetch_json()
    print("[PASS] contract kmart SKU fallback, NZ stores fail-closed, and fetch_json")
    raise SystemExit(0)
