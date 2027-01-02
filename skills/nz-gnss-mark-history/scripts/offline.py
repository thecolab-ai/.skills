#!/usr/bin/env python3
"""Run the CLI offline on saved source files. Shared by the contract and smoke tests."""
import io
import json
import sys
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
sys.path.insert(0, str(Path(__file__).resolve().parent))

import cli  # noqa: E402


def saved(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def ask(replies: dict, *args, code: int = 0, today: str = "2026-12-30", text: bool = False):
    """Answer `args` from `replies` ({address: text or exception}). Any other address is a test failure."""

    def fetch(url, hosts, **_):
        assert url in replies, f"unexpected request: {url}"
        if isinstance(replies[url], Exception):
            replies[url].source_url = url
            raise replies[url]
        return replies[url]

    out, err = io.StringIO(), io.StringIO()
    with patch.object(cli, "fetch", fetch), patch.object(cli, "today", lambda: date.fromisoformat(today)), \
            redirect_stdout(out), redirect_stderr(err):
        status = cli.main([*args] if text else [*args, "--json"])
    assert status == code, (status, out.getvalue()[-2000:], err.getvalue())
    if text:
        return out.getvalue() + err.getvalue()
    data = json.loads(out.getvalue())
    assert "status" not in data
    meta = data["meta"]
    assert meta["source_url"] and meta["publisher"] and meta["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code, data
    else:
        assert "error" not in data
    return data


def live(*args) -> dict:
    out = io.StringIO()
    with redirect_stdout(out):
        cli.main([*args, "--json"])
    return json.loads(out.getvalue())


def network_errors(replies: dict, *args) -> None:
    """Blocked, limited and unreachable sources are errors, never empty answers."""
    for url in replies:
        cases = ((cli_errors.Blocked("HTTP 403"), 4), (cli_errors.FetchError("timed out"), 5),
                 (cli_errors.UnexpectedReply("HTTP 404"), 6), (cli_errors.RateLimited("HTTP 429", retry_after="60"), 4))
        for problem, code in cases:
            failed = ask({**replies, url: problem}, *args, code=code)
            assert failed["meta"]["source_url"] == url
        assert failed["error"]["retry_after"] == "60"
        ask({**replies, url: "<html>maintenance</html>"}, *args, code=6)
        ask({**replies, url: ""}, *args, code=6)


from source import nzfetch as cli_errors  # noqa: E402
