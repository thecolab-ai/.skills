#!/usr/bin/env python3
"""Run the command line against saved replies, for the tests."""
from __future__ import annotations

import io
import json
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import kit

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"


def saved(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def invoke(main, args, replies, expected=0, *, text=False):
    """`replies` maps each address to bytes or an exception. An address that is not listed fails the test."""
    asked = []

    def reply(url, **_):
        asked.append(url)
        assert url in replies, f"unexpected request: {url}"
        if isinstance(replies[url], Exception):
            raise replies[url]
        return replies[url], "text/html", url

    out, err = io.StringIO(), io.StringIO()
    with patch.object(kit.nzfetch, "fetch_bytes", reply), patch.object(kit.time, "sleep"), \
            redirect_stdout(out), redirect_stderr(err):
        code = main([*args] if text else [*args, "--json"])
    assert code == expected, (code, out.getvalue()[:2000], err.getvalue())
    if text:
        return out.getvalue() + err.getvalue()
    data = json.loads(out.getvalue())
    assert set(data) == ({"meta", "results", "error"} if code else {"meta", "results"})
    assert data["meta"]["source_url"] and data["meta"]["publisher"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    else:
        assert isinstance(data["meta"]["partial"], bool) and data["meta"]["returned"] == len(data["results"])
    data["asked"] = asked
    return data


def check_failures(main, args, replies, url):
    """Blocked, down, missing, cut off and rate-limited replies are errors, never empty answers."""
    limited = kit.nzfetch.RateLimited("HTTP 429", retry_after="60")
    for failure, code in ((kit.nzfetch.Blocked("HTTP 403"), 4), (kit.nzfetch.FetchError("timed out"), 5),
                          (kit.nzfetch.UnexpectedReply("HTTP 404"), 6), (b"", 6), (b"<html><body>", 6),
                          (b"<html><body><p>Back soon</p></body></html>", 6)):
        invoke(main, args, {**replies, url: failure}, code)
    assert invoke(main, args, {**replies, url: limited}, 4)["error"]["retry_after"] == "60"


def live(main, args):
    """One live question. Returns the answer, or None when the source is blocked or down."""
    out = io.StringIO()
    with redirect_stdout(out):
        code = main([*args, "--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print("[SKIP]", " ".join(args), "-", data["error"]["message"])
        return None
    assert code == 0, f"[FAIL] {' '.join(args)}: {data.get('error')}"
    return data
