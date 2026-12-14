#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402


def _load_cli():
    cli_path = Path(__file__).resolve().parent / "cli.py"
    spec = importlib.util.spec_from_file_location("newworld_nz_contract_cli", cli_path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_exchange_handles_auth_http_error_without_traceback() -> None:
    cli = _load_cli()
    with mock.patch.object(cli, "auth_http", side_effect=cli.AuthHTTPError(502, "BAD_GATEWAY", "upstream error")):
        try:
            cli.exchange_for_newworld_tokens("access", "refresh", "dev-1")
        except SystemExit as exc:
            assert exc.code != 0
        else:
            raise AssertionError("exchange_for_newworld_tokens did not exit on AuthHTTPError")


def test_public_commands_fail_closed_on_none_or_bad_shape() -> None:
    cli = _load_cli()
    for bad in (None, "bad", {"unexpected": 1}):
        with mock.patch.object(cli, "api", return_value=bad):
            try:
                cli.cmd_stores(SimpleNamespace(query="", limit=5, json=True))
            except SystemExit as exc:
                assert exc.code == 6, f"cmd_stores expected exit 6 on {bad!r}, got {exc.code}"
            else:
                raise AssertionError(f"cmd_stores failed open on {bad!r}")

    # Valid list body for stores must NOT crash with AttributeError
    with mock.patch.object(cli, "api", return_value=[{"id": "1", "name": "Test Store", "address": "1 Main St"}]):
        cli.cmd_stores(SimpleNamespace(query="", limit=5, json=True))

    for bad in (None, [], {"unexpected": 1}):
        with mock.patch.object(cli, "api", return_value=bad):
            try:
                cli.cmd_search(SimpleNamespace(query="milk", store_id="s1", limit=5, page=1, promo=False, json=True))
            except SystemExit as exc:
                assert exc.code == 6, f"cmd_search expected exit 6 on {bad!r}, got {exc.code}"
            else:
                raise AssertionError(f"cmd_search failed open on {bad!r}")

        with mock.patch.object(cli, "api", return_value=bad):
            try:
                cli.cmd_product(SimpleNamespace(product_ids=["12345"], store_id="s1", json=True))
            except SystemExit as exc:
                assert exc.code == 6, f"cmd_product expected exit 6 on {bad!r}, got {exc.code}"
            else:
                raise AssertionError(f"cmd_product failed open on {bad!r}")


def test_update_commands_require_quantity() -> None:
    cli = _load_cli()
    parser = cli.build_parser(include_account=True)
    for argv in (["list-update", "list-1", "12345"], ["cart-update", "12345"]):
        try:
            parser.parse_args(argv)
        except SystemExit as exc:
            assert exc.code == 2
        else:
            raise AssertionError(f"{argv[0]} silently defaulted --quantity instead of requiring it")


if __name__ == "__main__":
    rc = run_contract_test(Path(__file__).resolve().parents[1])
    if rc != 0:
        raise SystemExit(rc)
    test_exchange_handles_auth_http_error_without_traceback()
    test_public_commands_fail_closed_on_none_or_bad_shape()
    test_update_commands_require_quantity()
    print("[PASS] contract newworld-nz AuthHTTPError handling, payload validation, and required --quantity")
    raise SystemExit(0)
