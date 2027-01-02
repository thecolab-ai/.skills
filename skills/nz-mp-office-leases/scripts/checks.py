#!/usr/bin/env python3
"""Offline helpers for this skill's tests: canned replies instead of the network."""
from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"


def fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def invoke(code: int, replies, *args: str) -> dict:
    """Run a command with *replies* ({address: bytes}, or one error for every address) and check its exit code."""
    def fetch(url, **_):
        if isinstance(replies, Exception):
            raise replies
        if url not in replies:
            raise AssertionError(f"unexpected request for {url}")
        reply = replies[url]
        if isinstance(reply, Exception):
            raise reply
        return reply, "text/html", url

    out, err = io.StringIO(), io.StringIO()
    with patch("source.nzfetch.fetch_bytes", fetch), redirect_stdout(out), redirect_stderr(err):
        result = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert result == code, (args, result, data.get("error"), data["meta"])
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith("https://")
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    else:
        assert "error" not in data and data["meta"]["returned"] == len(data["results"])
        assert data["meta"]["retrieved_at_nz"][-6:] in ("+12:00", "+13:00")
        with patch("source.nzfetch.fetch_bytes", fetch), redirect_stdout(io.StringIO()) as text:
            assert cli.main(list(args)) == 0
        assert data["meta"]["source_url"] in text.getvalue()
        assert data["results"] or "No matching records." in text.getvalue()
        assert not data["meta"]["partial"] or "PARTIAL" in text.getvalue()
    return data


def check_failures(*args: str) -> None:
    """A blocked, limited, unreachable or changed source is an error of its own, never an empty answer."""
    import nzfetch

    invoke(4, nzfetch.Blocked("HTTP 403"), *args)
    limited = invoke(4, nzfetch.RateLimited("HTTP 429", retry_after="120"), *args)
    assert limited["error"]["retry_after"] == "120"
    invoke(5, nzfetch.FetchError("timed out"), *args)
    invoke(6, nzfetch.UnexpectedReply("HTTP 404"), *args)
    invoke(6, nzfetch.WrongPage("redirected elsewhere"), *args)
    invoke(2, {}, args[0], "--not-an-option")


def smoke(offline, *commands) -> int:
    """The fixture checks, then each live command with its own check of the answer."""
    offline()
    print("[PASS] fixture parser and failures")
    failed = 0
    for args, test in commands:
        data, name = cli.lookup(list(args)), " ".join(args)
        if "error" in data:
            skip = data["error"]["code"] in (4, 5)
            print("[SKIP]" if skip else "[FAIL]", "live", name, data["error"]["message"])
            failed += not skip
        elif test(data):
            print("[PASS] live", name, data["meta"]["returned"], "records")
        else:
            print("[FAIL] live", name, "answered unexpectedly", json.dumps(data)[:300])
            failed += 1
    return 1 if failed else 0


def contract(offline) -> int:
    from contract_test import audit_skill

    report = audit_skill(ROOT)
    print(json.dumps(report, indent=2))
    if not report["ok"]:
        return 1
    offline()
    print("[PASS] offline parser, failure and output checks")
    return 0
