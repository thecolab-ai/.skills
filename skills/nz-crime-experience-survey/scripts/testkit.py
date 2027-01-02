#!/usr/bin/env python3
"""Offline helpers for the contract and smoke tests: run the CLI against saved replies."""
from __future__ import annotations

import io
import json
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
import skillbase

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"


def ask(*arguments: str, replies=None, expect: int = 0) -> dict:
    """Run with --json. ``replies`` answers each URL; without it the run must not use the network."""
    def offline(url, hosts, **options):
        if replies is None:
            raise AssertionError(f"unexpected request: {url}")
        reply = replies(url)
        if isinstance(reply, Exception):
            raise reply
        return reply

    out, err = io.StringIO(), io.StringIO()
    with patch.object(skillbase, "fetch", offline), redirect_stdout(out), redirect_stderr(err):
        code = cli.main([*arguments, "--json"])
    data = json.loads(out.getvalue())
    assert code == expect, (arguments, code, data.get("error"))
    assert not err.getvalue(), err.getvalue()
    assert "status" not in data
    meta = data["meta"]
    assert meta["source_url"].startswith("https://") and meta["publisher"] and meta["retrieved_at"].endswith("Z")
    if expect:
        assert data["error"]["code"] == expect and data["results"] == [], data
    else:
        assert "error" not in data and meta["returned"] == len(data["results"])
        with patch.object(skillbase, "fetch", offline), redirect_stdout(io.StringIO()) as text:
            assert cli.main(list(arguments)) == 0
        assert meta["source_url"] in text.getvalue() and "Retrieved" in text.getvalue()
        if not data["results"]:
            assert "no " in text.getvalue().lower(), text.getvalue()
    return data


def live(*arguments: str) -> dict | None:
    """One live answer, or None after printing a [SKIP] when the source is blocked or down."""
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main([*arguments, "--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print(f"[SKIP] {' '.join(arguments)}: {data['error']['message']}")
        return None
    assert code == 0, f"[FAIL] {' '.join(arguments)}: {data['error']['message']}"
    return data


def failures(*arguments: str) -> None:
    """The outcomes every command shares: a block, an outage and a page that is not the expected one."""
    for reply, code in ((skillbase.Fail(4, "network error: blocked", "60"), 4),
                        (skillbase.Fail(5, "network error: timed out"), 5),
                        (b"<html><title>Maintenance</title></html>", 6), (b"", 6)):
        data = ask(*arguments, replies=lambda url: reply, expect=code)
        if code == 4:
            assert data["error"]["retry_after"] == "60"
    ask("--thecolab-invalid-option", expect=2)
