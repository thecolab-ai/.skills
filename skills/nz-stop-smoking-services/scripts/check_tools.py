#!/usr/bin/env python3
"""Shared steps for this skill's offline and live checks."""
from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
from unittest.mock import patch

import runtime

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"


def invoke(cli, *args: str) -> tuple[int, dict]:
    """Run a command with --json, checking what every answer must carry."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main([*args, "--json"])
    assert not err.getvalue(), err.getvalue()
    data = json.loads(out.getvalue())
    meta = data["meta"]
    assert "status" not in data and meta["source_url"].startswith("https://") and meta["publisher"]
    assert meta["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    else:
        assert "error" not in data and meta["returned"] == len(data["results"]) and "partial" in meta
        with contextlib.redirect_stdout(out):
            assert cli.main(list(args)) == 0
        assert "Source: " in out.getvalue().split("\n}\n")[-1]
    return code, data


def failures(cli, *args: str) -> None:
    """A block, an outage and a missing page each fail in their own way, never as an empty answer."""
    cases = [(runtime.nzfetch.RateLimited("HTTP 429", retry_after="45"), 4), (runtime.nzfetch.Blocked("challenge"), 4),
             (runtime.nzfetch.FetchError("timed out"), 5), (runtime.nzfetch.UnexpectedReply("HTTP 404"), 6),
             (runtime.nzfetch.WrongPage("redirected"), 6)]
    for exc, expected in cases:
        with patch.object(runtime.nzfetch, "fetch_bytes", side_effect=exc):
            code, data = invoke(cli, *args)
        assert code == expected, (code, expected, data)
        assert data["error"].get("retry_after") == getattr(exc, "retry_after", None)


def live(cli, label: str, args: list[str], check) -> bool:
    """One live request. A block or an outage is a skip, a changed source is a failure."""
    code, data = invoke(cli, *args)
    if code in (4, 5):
        print(f"[SKIP] live {label}: {data['error']['message']}")
        return True
    if code:
        print(f"[FAIL] live {label}: {data['error']['message']}")
        return False
    try:
        check(data)
    except (AssertionError, KeyError, IndexError, TypeError) as exc:
        print(f"[FAIL] live {label}: {type(exc).__name__}: {exc}")
        return False
    print(f"[PASS] live {label}: {len(data['results'])} result(s), partial={data['meta']['partial']}")
    return True
