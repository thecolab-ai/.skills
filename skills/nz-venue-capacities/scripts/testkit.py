#!/usr/bin/env python3
"""Helpers shared by this skill's contract and smoke tests."""
import io
import json
import re
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

import cli
import runtime

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"


def fixture(name):
    return (FIXTURES / name).read_bytes().decode("utf-8")


def call(args, replies, today="2026-12-30", as_json=True):
    """Run the CLI offline. `replies` maps a URL (or a function) to text, or to an exception."""
    asked = []

    def reply(url, **options):
        asked.append(url)
        body = replies(url) if callable(replies) else replies[url]
        if isinstance(body, Exception):
            raise body
        if options.get("is_challenge") and options["is_challenge"](body):
            raise runtime.nzfetch.Blocked("bot-challenge interstitial")
        return body.encode("utf-8"), "", url

    out, err = io.StringIO(), io.StringIO()
    now = datetime.fromisoformat(today + "T12:00:00").replace(tzinfo=ZoneInfo("Pacific/Auckland"))
    with patch.object(runtime.nzfetch, "fetch_bytes", side_effect=reply), redirect_stdout(out), redirect_stderr(err):
        if hasattr(cli, "nztime"):
            with patch.object(cli.nztime, "now", return_value=now):
                code = cli.main([*args, *(["--json"] if as_json else [])])
        else:
            code = cli.main([*args, *(["--json"] if as_json else [])])
    return code, out.getvalue(), err.getvalue(), asked


def ask(args, replies, expected=0, **options):
    """The JSON envelope, after checking what every answer must have."""
    code, out, err, asked = call(args, replies, **options)
    assert code == expected and not err, (args, code, out[-600:], err)
    data = json.loads(out)
    assert "status" not in data
    meta = data["meta"]
    assert meta["publisher"] and meta["source_url"].startswith("https://")
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT[\d:]+Z", meta["retrieved_at"]), meta
    if expected:
        assert data["results"] == [] and data["error"]["code"] == expected, data
        assert expected != 2 or data["error"]["type"] == "invalid_input"
    else:
        assert "error" not in data and meta["returned"] == len(data["results"])
        assert meta["partial"] == bool(meta["skipped"]) and meta["skipped_count"] == len(meta["skipped"])
    data["asked"] = asked
    return data


def check_failures(args, replies, url):
    """A refusal, an outage, a missing page, a cut-off page and a challenge are never an answer."""
    fail = runtime.nzfetch
    limited = fail.RateLimited("HTTP 429", retry_after="120")
    assert ask(args, {**replies, url: limited}, 4)["error"]["retry_after"] == "120"
    ask(args, {**replies, url: fail.Blocked("HTTP 403")}, 4)
    ask(args, {**replies, url: fail.FetchError("timed out")}, 5)
    ask(args, {**replies, url: fail.UnexpectedReply("HTTP 404")}, 6)
    ask(args, {**replies, url: "<title>One moment, please...</title> your request is being verified"}, 4)
    ask(args, {**replies, url: ""}, 6)
    code, out, err, _ = call(args, {**replies, url: fail.FetchError("timed out")}, as_json=False)
    assert code == 5 and not out and "timed out" in err


def live(args, check):
    """One bounded live question. Returns 1 on failure and prints the reason."""
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    label = " ".join(args)
    if code in (4, 5):
        print(f"[SKIP] live {label}: {data['error']['message']}")
        return 0
    if code:
        print(f"[FAIL] live {label}: {data['error']['message']}")
        return 1
    check(data)
    print(f"[PASS] live {label}: {len(data['results'])} results, data date {data['meta'].get('latest_data')}")
    return 0
