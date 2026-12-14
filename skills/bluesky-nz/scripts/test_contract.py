#!/usr/bin/env python3
"""Deterministic repository contract test and parser checks for bluesky-nz."""
from __future__ import annotations

import argparse
import importlib.util
import sys
from pathlib import Path
from unittest.mock import patch

SKILL = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402

spec = importlib.util.spec_from_file_location("bluesky_contract_cli", Path(__file__).with_name("cli.py"))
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
    # 1. get() must pass allowed_hosts={"api.bsky.app"} to nzfetch.fetch_json
    seen: list[dict] = []

    def fake_fetch_json(url, **kwargs):
        seen.append({"url": url, **kwargs})
        return {"posts": []}

    with patch.object(cli.nzfetch, "fetch_json", side_effect=fake_fetch_json):
        cli.get("app.bsky.feed.searchPosts", {"q": "wellington"})
    assert len(seen) == 1
    assert set(seen[0].get("allowed_hosts") or ()) == {"api.bsky.app"}, f"missing allowed_hosts: {seen[0]!r}"

    # 2. cmd_search must fail closed on non-dict or schema-drifted JSON (never AttributeError or silent empty)
    search_args = argparse.Namespace(query="wellington", limit=5, sort="latest", since=None, lang=None, json=True)
    for bad in ([], None, {"unexpected": True}, {"posts": "not-a-list"}, {"posts": ["not-a-dict"]}):
        with patch.object(cli, "get", return_value=(bad, "https://api.bsky.app/xrpc/app.bsky.feed.searchPosts")):
            assert_exits_nonzero(lambda: cli.cmd_search(search_args), f"cmd_search bad payload {bad!r}")

    # 3. cmd_profile must fail closed on non-dict JSON or missing handle (never profile/None)
    profile_args = argparse.Namespace(handle="bsky.app", json=True)
    for bad in ([], None, {}, {"displayName": "No Handle"}):
        with patch.object(cli, "get", return_value=(bad, "https://api.bsky.app/xrpc/app.bsky.actor.getProfile")):
            assert_exits_nonzero(lambda: cli.cmd_profile(profile_args), f"cmd_profile bad payload {bad!r}")


if __name__ == "__main__":
    fixture_checks()
    raise SystemExit(run_contract_test(SKILL))
