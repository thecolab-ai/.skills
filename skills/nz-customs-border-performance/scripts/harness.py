#!/usr/bin/env python3
"""Small helpers for this skill's offline and live checks."""
from __future__ import annotations

import contextlib
import io
import json
import sys
from pathlib import Path
from unittest.mock import patch

import cli
import runner
from runner import nzfetch

SKILL = Path(__file__).resolve().parents[1]
FIXTURES = SKILL / "tests" / "fixtures"


def fixture(name):
    return (FIXTURES / name).read_bytes()


def call(*args):
    """Run a command with --json and return (exit code, payload)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main([*args, "--json"])
    assert not err.getvalue(), err.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["meta"]["source_url"].startswith("https://") and payload["meta"]["retrieved_at"].endswith("Z")
    assert "status" not in payload and isinstance(payload["results"], list)
    if code:
        assert payload["error"]["code"] == code and payload["results"] == []
    else:
        assert "error" not in payload
    return code, payload


def text(*args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        assert cli.main(list(args)) == 0
    return out.getvalue()


@contextlib.contextmanager
def offline(replies):
    """Serve saved replies by address. A reply may be bytes or an exception; the key found furthest along wins."""
    asked = []

    def fetch(url, host, **_):
        asked.append(url)
        for key in sorted(replies, key=lambda k: (bool(k), url.rfind(k) + len(k), len(k)), reverse=True):
            if key in url:
                if isinstance(replies[key], Exception):
                    raise replies[key]
                return replies[key]
        raise AssertionError(f"unexpected request {url}")
    with patch.object(cli, "fetch", fetch):
        yield asked


def failures(*args, key=""):
    """Blocks, outages and moved pages must be errors with their own exit codes, never an empty answer."""
    for error, code in ((nzfetch.Blocked("challenge"), 4), (nzfetch.RateLimited("HTTP 429", retry_after="30"), 4),
                        (nzfetch.FetchError("timed out"), 5), (nzfetch.UnexpectedReply("HTTP 404"), 6),
                        (nzfetch.WrongPage("redirected"), 6), (runner.SourceError("changed"), 6)):
        with offline({key: error}):
            got, payload = call(*args)
        assert got == code, (error, got)
        if code == 4 and "429" in str(error):
            assert payload["error"]["retry_after"] == "30"


def live(checks):
    """Bounded live checks. Returns the exit code: an outage skips, anything else must hold."""
    failed = 0
    for label, args, check in checks:
        code, payload = call(*args)
        if code in (4, 5):
            print(f"[SKIP] live {label}: {payload['error']['message']}")
            continue
        try:
            assert code == 0, payload.get("error")
            check(payload)
        except AssertionError as exc:
            print(f"[FAIL] live {label}: {exc}")
            failed = 1
        else:
            print(f"[PASS] live {label}")
    return failed


def contract(offline_checks):
    sys.path.insert(0, str(SKILL.parents[1] / "lib"))
    from contract_test import audit_skill
    offline_checks()
    result = audit_skill(SKILL)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1
