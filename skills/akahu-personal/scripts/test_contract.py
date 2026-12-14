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


def test_private_export_atomic_and_symlink_safety() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        base = Path(tmpdir)
        out_dir = base / "exports"
        out_dir.mkdir(mode=0o700)

        # (1) Overwriting an existing 0644 file must create a 0600 temp file in the same dir
        # and atomically os.replace() it, never writing to the old 0644 inode.
        existing = out_dir / "accounts.json"
        existing.write_text("old-public-content", encoding="utf-8")
        os.chmod(existing, 0o644)
        old_stat = os.lstat(existing)
        assert stat.S_IMODE(old_stat.st_mode) == 0o644

        observed_write_modes: list[int] = []
        observed_write_inodes: list[int] = []
        orig_fdopen = cli.os.fdopen

        def spy_fdopen(fd, *args, **kwargs):
            st = os.fstat(fd)
            observed_write_modes.append(stat.S_IMODE(st.st_mode))
            observed_write_inodes.append(st.st_ino)
            return orig_fdopen(fd, *args, **kwargs)

        with existing.open("r", encoding="utf-8") as old_handle:
            cli.os.fdopen = spy_fdopen
            try:
                cli.write_private_text(existing, "sensitive-banking-payload")
            finally:
                cli.os.fdopen = orig_fdopen

            assert observed_write_modes == [0o600], f"temp file mode during write must be 0600, got {[oct(m) for m in observed_write_modes]}"
            assert observed_write_inodes and observed_write_inodes[0] != old_stat.st_ino, (
                "write_private_text wrote into the pre-existing 0644 inode instead of a new temp file"
            )
            new_stat = os.lstat(existing)
            assert new_stat.st_ino != old_stat.st_ino, "existing file was not atomically replaced"
            assert stat.S_IMODE(new_stat.st_mode) == 0o600, f"expected 0600 after replace, got {oct(stat.S_IMODE(new_stat.st_mode))}"
            assert existing.read_text(encoding="utf-8") == "sensitive-banking-payload"
            old_handle.seek(0)
            assert old_handle.read() == "old-public-content", "old 0644 inode was modified during overwrite"
            assert sorted(p.name for p in out_dir.iterdir()) == ["accounts.json"], "temp file leaked in export directory"

        # (2) Pre-existing symlink at target path must be refused without touching symlink target.
        outside = base / "outside-target.txt"
        outside.write_text("sentinel-untouched", encoding="utf-8")
        os.chmod(outside, 0o644)
        link_path = out_dir / "me.json"
        os.symlink(outside, link_path)

        err_buf = io.StringIO()
        with contextlib.redirect_stderr(err_buf):
            exc = assert_exits(
                lambda: cli.write_private_text(link_path, "secret-data"),
                "pre-existing symlink target must be refused",
            )
        assert exc.code == 7, f"expected exit 7 for symlink refusal, got {exc.code!r}"
        assert outside.read_text(encoding="utf-8") == "sentinel-untouched", "symlink target was modified"
        assert stat.S_IMODE(outside.stat().st_mode) == 0o644, "symlink target permissions were modified"
        assert link_path.is_symlink(), "symlink itself should not have been replaced"
        assert sorted(p.name for p in out_dir.iterdir()) == ["accounts.json", "me.json"], "temp file leaked on symlink refusal"

        # (3) Pre-existing dangling symlink must also be refused without creating its target.
        dangling_target = base / "never-created.txt"
        dangling_link = out_dir / "dangling.json"
        os.symlink(dangling_target, dangling_link)
        with contextlib.redirect_stderr(io.StringIO()):
            exc_dangling = assert_exits(
                lambda: cli.write_private_text(dangling_link, "secret-data"),
                "dangling symlink target must be refused",
            )
        assert exc_dangling.code == 7, f"expected exit 7 for dangling symlink refusal, got {exc_dangling.code!r}"
        assert not dangling_target.exists(), "dangling symlink target must not be created"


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

    test_private_export_atomic_and_symlink_safety()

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
