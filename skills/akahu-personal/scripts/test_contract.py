#!/usr/bin/env python3
"""Deterministic repository contract test and security/parser fixture checks for akahu-personal."""
from __future__ import annotations

import argparse
import contextlib
import csv
import importlib.util
import io
import json
import os
import stat
import sys
import tempfile
import urllib.error
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
FIXTURES = SKILL / "tests" / "fixtures"
REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402
import nzfetch  # noqa: E402

spec = importlib.util.spec_from_file_location("akahu_contract_cli", Path(__file__).with_name("cli.py"))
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
    accounts_data = json.loads((FIXTURES / "accounts-sample.json").read_text(encoding="utf-8"))
    tx_data = json.loads((FIXTURES / "transactions-sample.json").read_text(encoding="utf-8"))

    # 1. Authenticated personal-banking requests must NEVER route through nzfetch (which retries 403 via FETCH_PROXY)
    client = cli.AkahuClient("https://api.akahu.io/v1", "app_token_fixture", "user_token_fixture")
    nzfetch_called = []
    orig_nzfetch = nzfetch.fetch_bytes
    nzfetch.fetch_bytes = lambda *a, **kw: (nzfetch_called.append((a, kw)) or (b"{}", "application/json", "https://api.akahu.io/v1/me"))

    seen_urls: list[str] = []

    class FakeResp:
        def __init__(self, body: bytes, final_url: str):
            self._body = body
            self._final_url = final_url
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def geturl(self):
            return self._final_url
        def read(self, n=-1):
            return self._body

    class FakeOpener:
        def open(self, req, timeout=30):
            seen_urls.append(req.full_url)
            if "forbidden" in req.full_url:
                raise urllib.error.HTTPError(
                    req.full_url,
                    403,
                    "Forbidden",
                    hdrs={},
                    fp=io.BytesIO(b'{"message":"insufficient scope"}'),
                )
            return FakeResp(b'{"success": true}', req.full_url)

    orig_build_opener = cli.urllib.request.build_opener
    cli.urllib.request.build_opener = lambda *handlers: FakeOpener()
    try:
        # Query merging when path already contains '?'
        res = client.request("GET", "/transactions?cursor=abc", params=[("limit", "5")])
        assert res == {"success": True}
        assert nzfetch_called == [], "personal banking request must not call nzfetch"
        assert seen_urls[-1] == "https://api.akahu.io/v1/transactions?cursor=abc&limit=5", f"corrupted query URL: {seen_urls[-1]!r}"

        # HTTP 403 must report Akahu auth/scope error cleanly without calling nzfetch
        err_buf = io.StringIO()
        with contextlib.redirect_stderr(err_buf):
            assert_exits(lambda: client.request("GET", "/forbidden"), "HTTP 403 scope error")
        assert "403" in err_buf.getvalue() and "insufficient scope" in err_buf.getvalue(), f"lost 403 detail: {err_buf.getvalue()!r}"
        assert nzfetch_called == [], "HTTP 403 must not fall back to nzfetch/proxy"
    finally:
        nzfetch.fetch_bytes = orig_nzfetch
        cli.urllib.request.build_opener = orig_build_opener

    # 2. Export writes private 0600 files atomically, redacts account numbers, and handles valid & empty /transactions
    with tempfile.TemporaryDirectory() as tmpdir:
        out_dir = Path(tmpdir) / "export"

        class FakeClient:
            def get(self, path, params=None):
                if path == "/me":
                    return {"success": True, "item": {"_id": "user_fixture"}}
                if path == "/accounts":
                    return accounts_data
                if path == "/transactions":
                    return tx_data
                raise AssertionError(path)

        orig_get_client = cli.get_client
        cli.get_client = lambda args: FakeClient()
        try:
            out_buf = io.StringIO()
            with contextlib.redirect_stdout(out_buf):
                cli.cmd_export(argparse.Namespace(out_dir=str(out_dir), limit=10, raw_account_numbers=False, json=True))
        finally:
            cli.get_client = orig_get_client

        for fname in ("me.json", "accounts.json", "transactions_recent.json", "transactions_recent.csv"):
            fpath = out_dir / fname
            assert fpath.is_file(), f"missing {fname}"
            mode = stat.S_IMODE(fpath.stat().st_mode)
            assert mode == 0o600, f"expected 0600 on {fname}, got {oct(mode)}"

        exported_accounts = json.loads((out_dir / "accounts.json").read_text(encoding="utf-8"))
        assert exported_accounts["items"][0]["formatted_account"] == "xx-xxxx-xxxxxxx-00"
        with (out_dir / "transactions_recent.csv").open(encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
        assert len(rows) == 1
        assert rows[0]["description"] == "Transfer to xx-xxxx-xxxxxxx-01"
        assert rows[0]["category_group"] == "Food" and rows[0]["category"] == "Supermarkets"

        # Empty/None /transactions must fail closed cleanly (not uncaught AttributeError)
        class EmptyTxClient(FakeClient):
            def get(self, path, params=None):
                return None if path == "/transactions" else super().get(path, params)

        cli.get_client = lambda args: EmptyTxClient()
        try:
            out_dir2 = Path(tmpdir) / "export2"
            assert_exits(
                lambda: cli.cmd_export(argparse.Namespace(out_dir=str(out_dir2), limit=10, raw_account_numbers=False, json=True)),
                "None /transactions payload must fail closed",
            )
        finally:
            cli.get_client = orig_get_client

    # 3. print_human handles non-dict items without AttributeError
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        cli.print_human({"items": ["non-dict-entry"]})
    assert "non-dict-entry" in buf.getvalue()

    # 4. Mutation guard blocks POST without --i-understand-this-can-mutate
    assert_exits(
        lambda: cli.cmd_endpoint(
            argparse.Namespace(
                method="POST",
                path="/transfers",
                i_understand_this_can_mutate=False,
                data_json=None,
                data_file=None,
                param=[],
                raw_account_numbers=False,
                json=True,
                base_url=cli.DEFAULT_BASE_URL,
                app_token_env="AKAHU_APP_TOKEN",
                user_token_env="AKAHU_USER_TOKEN",
            )
        ),
        "POST without mutation ack must fail",
    )


if __name__ == "__main__":
    fixture_checks()
    raise SystemExit(run_contract_test(SKILL))
