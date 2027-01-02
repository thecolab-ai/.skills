#!/usr/bin/env python3
"""Runs this skill's commands for its tests: offline against saved pages, or live."""
from __future__ import annotations

import io
import json
import subprocess
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
import common

SKILL = Path(__file__).resolve().parents[1]
FIXTURES = SKILL / "tests" / "fixtures"


def fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def ask(args: list[str], pages: dict, *, text: bool = False):
    """Run a command offline. *pages* maps an address to its reply, or to the error to raise."""

    def reply(url, **_options):
        if url not in pages:
            raise AssertionError(f"asked for an address without a fixture: {url}")
        answer = pages[url]
        if isinstance(answer, Exception):
            raise answer
        return answer

    def reply_bytes(url, **options):
        answer = reply(url, **options)
        return answer if isinstance(answer, bytes) else answer.encode(), "", url

    out, err = io.StringIO(), io.StringIO()
    with patch.object(common.nzfetch, "fetch_text", side_effect=reply), \
            patch.object(common.nzfetch, "fetch_bytes", side_effect=reply_bytes), \
            redirect_stdout(out), redirect_stderr(err):
        code = cli.main([*args] if text else [*args, "--json"])
    if text:
        return code, out.getvalue() + err.getvalue()
    payload = json.loads(out.getvalue())
    meta = payload["meta"]
    assert meta["source_url"].startswith("https://") and meta["publisher"] and meta["retrieved_at"].endswith("Z")
    assert "status" not in payload and isinstance(payload["results"], list)
    if code:
        assert payload["error"]["code"] == code and payload["results"] == [], payload
    else:
        assert "error" not in payload
    return code, payload


def good(args: list[str], pages: dict) -> dict:
    code, payload = ask(args, pages)
    assert code == 0, payload
    return payload


def bad(args: list[str], pages: dict, code: int, *says: str) -> dict:
    got, payload = ask(args, pages)
    assert got == code, (got, payload)
    for part in says:
        assert part in payload["error"]["message"], payload["error"]["message"]
    return payload


def check_outages(args: list[str], url: str) -> None:
    """Blocked, limited and failed requests are errors, never empty answers."""
    bad(args, {url: common.nzfetch.Blocked("blocked after 403")}, 4, "network error")
    limited = bad(args, {url: common.nzfetch.RateLimited("429", retry_after="60")}, 4)
    assert limited["error"]["retry_after"] == "60"
    bad(args, {url: common.nzfetch.FetchError("timed out")}, 5, "network error")
    bad(args, {url: "<html><body><h1>Moved</h1></body></html>"}, 6)
    bad(args, {url: "<html><body><h1>Cut"}, 6)


def live(args: list[str]) -> dict | None:
    """One live command. None, with a [SKIP] line, when the source cannot be reached from here."""
    probe = subprocess.run([sys.executable, str(Path(__file__).with_name("cli.py")), *args, "--json"],
                           capture_output=True, text=True, timeout=110, check=False)
    payload = json.loads(probe.stdout) if probe.stdout.strip() else {}
    if probe.returncode in (4, 5):
        print("[SKIP] live:", payload["error"]["message"])
        return None
    if probe.returncode:
        print("[FAIL] live:", " ".join(args), (payload.get("error") or {}).get("message") or probe.stderr[-400:])
        raise SystemExit(1)
    return payload
