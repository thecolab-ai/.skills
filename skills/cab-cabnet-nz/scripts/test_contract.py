#!/usr/bin/env python3
"""Deterministic repository contract test and parser fixture checks for cab-cabnet-nz."""
from __future__ import annotations

import argparse
import contextlib
import importlib.util
import io
import json
import sys
from pathlib import Path
from unittest.mock import patch

SKILL = Path(__file__).resolve().parents[1]
FIXTURES = SKILL / "tests" / "fixtures"
REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402

spec = importlib.util.spec_from_file_location("cab_contract_cli", Path(__file__).with_name("cli.py"))
assert spec and spec.loader
cli = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = cli
spec.loader.exec_module(cli)


def fixture_checks() -> None:
    search_raw = json.loads((FIXTURES / "cab-search.json").read_text(encoding="utf-8"))
    cats_raw = json.loads((FIXTURES / "categories.json").read_text(encoding="utf-8"))

    # 1. Valid fixtures parse cleanly
    with patch.object(cli, "read_json", return_value=(search_raw, cli.CAB_SEARCH_URL, 200)):
        rows, meta, _ = cli.cab_search("welfare report")
    assert len(rows) == 1 and rows[0]["url"] == "https://www.cab.org.nz/news/fixture-welfare-report"
    assert rows[0]["description"] == "Summary of & enquiry themes."
    assert meta["total_results"] == 1

    flat = cli.flatten_categories(cats_raw)
    assert len(flat) == 2 and flat[1]["path"] == "Housing, land and environment > Tenancy"

    # 2. Non-dict / schema-drifted JSON must fail closed (never uncaught AttributeError or silent empty)
    for bad in ([], None, {"unexpected": True}, {"results": {"results": ["bad"]}}):
        with patch.object(cli, "read_json", return_value=(bad, cli.CAB_SEARCH_URL, 200)):
            try:
                cli.cab_search("welfare")
            except cli.UpstreamUnavailable:
                pass
            else:
                raise AssertionError(f"cab_search accepted malformed JSON: {bad!r}")

    for bad_ckan in ([], None, {"success": True, "result": "bad"}, {"success": True, "result": {"results": ["bad"]}}):
        with patch.object(cli, "read_json", return_value=(bad_ckan, cli.DATA_GOVT_API, 200)):
            res = cli.data_gov_search("CAB", 5)
            assert "error" in res, f"data_gov_search accepted malformed JSON: {bad_ckan!r} -> {res!r}"

    try:
        cli.flatten_categories([None])  # type: ignore[list-item]
    except cli.UpstreamUnavailable:
        pass
    else:
        raise AssertionError("flatten_categories accepted non-dict node")

    # 3. Empty/punctuation --category or --query must NOT match every item
    for bad_cat in ("", "   ", "!!!"):
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                cli.cmd_trends(argparse.Namespace(category=bad_cat, json=True))
        except SystemExit as exc:
            assert exc.code != 0
        else:
            payload = json.loads(out.getvalue())
            assert payload["trends"] == [], f"punctuation category {bad_cat!r} matched {len(payload['trends'])} trends"

    for bad_q in ("", "   ", "!!!"):
        out = io.StringIO()
        with patch.object(cli, "load_categories", return_value=(flat, cli.CATEGORY_URL)):
            try:
                with contextlib.redirect_stdout(out):
                    cli.cmd_categories(argparse.Namespace(query=bad_q, limit=50, json=True))
            except SystemExit as exc:
                assert exc.code != 0
            else:
                payload = json.loads(out.getvalue())
                assert payload["categories"] == [], f"punctuation query {bad_q!r} matched all categories"

    # 4. read_json uses nzfetch with allowed_hosts and rejects off-host URLs
    seen: list[dict] = []

    def fake_fetch_bytes(url, **kwargs):
        seen.append({"url": url, **kwargs})
        return b"[]", "application/json", url

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=fake_fetch_bytes):
        cli.read_json(cli.CATEGORY_URL)
    assert len(seen) == 1
    assert set(seen[0].get("allowed_hosts") or ()) == {"catalogue.data.govt.nz", "www.cab.org.nz"}

    try:
        cli.fetch("https://evil.invalid/steal")
    except cli.UpstreamUnavailable:
        pass
    else:
        raise AssertionError("off-host URL was not rejected by fetch()")


if __name__ == "__main__":
    fixture_checks()
    raise SystemExit(run_contract_test(SKILL))
