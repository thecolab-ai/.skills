#!/usr/bin/env python3
"""Offline helpers for this skill's tests: canned replies, and the failures every command must report."""
from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
from unittest.mock import patch

import base
import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"


def fixture(name):
    return (FIXTURES / name).read_bytes()


def ask(replies, *argv):
    """The JSON answer to `argv` when the source gives `replies`: {part of the address: body or exception}."""
    def fetch(url, **_kw):
        for part, body in replies.items():
            if part in url:
                if isinstance(body, Exception):
                    raise body
                return (body if isinstance(body, bytes) else body.encode()), "", url
        raise AssertionError(f"unexpected request {url}")
    out = io.StringIO()
    with patch.object(base.nzfetch, "fetch_bytes", side_effect=fetch), contextlib.redirect_stdout(out):
        code = cli.main([*argv, "--json"])
    answer = json.loads(out.getvalue())
    assert code == answer.get("error", {}).get("code", 0) and "status" not in answer
    assert answer["meta"]["source_url"].startswith("https://") and answer["meta"]["retrieved_at"].endswith("Z")
    assert not ("error" in answer and answer["results"])
    return answer


def code(replies, *argv):
    return ask(replies, *argv).get("error", {}).get("code", 0)


def failures(replies, *argv):
    """Each page this question needs, failing in turn, gives its own error and never an empty answer."""
    limited = base.nzfetch.RateLimited("429", retry_after="45")
    gone = base.nzfetch.UnexpectedReply("HTTP 404")
    assert code(replies, *argv) == 0
    for part in replies:
        for problem, expected in ((base.nzfetch.Blocked("challenge"), 4), (limited, 4), (base.nzfetch.FetchError("timed out"), 5),
                                  (gone, 6), (base.nzfetch.WrongPage("redirected"), 6), (b"", 6), (b"<html><p>Sorry</p></html>", 6)):
            answer = ask({**replies, part: problem}, *argv)
            assert answer.get("error", {}).get("code") == expected, (part, problem, answer.get("error"))
            if problem is limited:
                assert answer["error"]["retry_after"] == "45"
    assert code(replies, "--no-such-option") == 2
