"""Test helpers: answer the command line from saved replies instead of the network."""
from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import kit

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"


def saved(name):
    return (FIXTURES / name).read_text(encoding="utf-8")


def run(cli, replies, *argv):
    """(exit code, stdout, stderr) of a command. `replies` maps an address, or a function of it, to text or an exception."""
    def fetch(url, **options):
        assert options.get("allowed_hosts") and options.get("timeout"), f"unbounded request to {url}"
        reply = replies(url) if callable(replies) else replies.get(url)
        if reply is None:
            raise kit.nzfetch.UnexpectedReply(f"HTTP 404 from {url}")
        if isinstance(reply, Exception):
            raise reply
        body = reply if isinstance(reply, bytes) else (reply if isinstance(reply, str) else json.dumps(reply)).encode("utf-8")
        return body, "text/html", url

    out, err = io.StringIO(), io.StringIO()
    with patch("time.sleep"), patch.object(kit.nzfetch, "fetch_bytes", fetch), redirect_stdout(out), redirect_stderr(err):
        code = cli.main(list(argv))
    return code, out.getvalue(), err.getvalue()


def ask(cli, replies, *argv, code=0):
    """The JSON answer, after checking the parts that every answer must have."""
    got, out, err = run(cli, replies, *argv, "--json")
    assert got == code, (got, out[-1500:], err)
    assert not err, err
    data = json.loads(out)
    assert set(data) <= {"meta", "results", "error"}, set(data)
    assert data["meta"]["source_url"].startswith("https://") and data["meta"]["publisher"]
    assert data["meta"]["retrieved_at"].endswith("Z") and isinstance(data["results"], list)
    if code:
        assert data["error"]["code"] == code and data["results"] == [], data
    else:
        assert "error" not in data
    return data


def failures(cli, *argv):
    """A block, a limit, an outage and a missing page must each be a clear error, never an empty answer."""
    net = kit.nzfetch
    ask(cli, lambda url: net.Blocked("bot challenge"), *argv, code=4)
    limited = ask(cli, lambda url: net.RateLimited("HTTP 429", retry_after="30"), *argv, code=4)
    assert limited["error"]["retry_after"] == "30"
    ask(cli, lambda url: net.FetchError("timed out"), *argv, code=5)
    ask(cli, lambda url: None, *argv, code=6)
    ask(cli, lambda url: "", *argv, code=6)
    code, out, err = run(cli, lambda url: net.FetchError("timed out"), *argv)
    assert code == 5 and not out and "timed out" in err
