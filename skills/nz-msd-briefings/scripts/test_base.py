"""Offline helpers for this skill's tests: canned replies in place of the network."""
from __future__ import annotations

import io
import json
import sys
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import cli  # noqa: E402
import skill_base as base  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"


def fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def invoke(*args: str, replies: dict, expected: int = 0, today: date | None = None, text: bool = False):
    """Run the CLI. ``replies`` maps a URL to bytes, text or an exception. An unlisted URL fails the test."""
    asked: list[str] = []
    real_today = base.today

    def reply(url, **_options):
        asked.append(url)
        found = replies[url]
        if isinstance(found, Exception):
            raise found
        return (found.encode() if isinstance(found, str) else found), "text/html", url

    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err), patch.object(base.nzfetch, "fetch_bytes", reply), \
            patch.object(base, "today", lambda: today or real_today()):
        code = cli.main([*args] if text else [*args, "--json"])
    assert code == expected, (args, code, out.getvalue()[-1500:], err.getvalue())
    if text:
        return out.getvalue() + err.getvalue()
    assert not err.getvalue(), err.getvalue()
    data = json.loads(out.getvalue())
    assert "status" not in data
    assert data["meta"]["source_url"].startswith("https://") and data["meta"]["retrieved_at"].endswith("Z")
    assert data["meta"]["publisher"] and data["meta"]["timezone"] == "Pacific/Auckland"
    if code:
        assert data["results"] == [] and data["error"]["code"] == code and data["error"]["message"]
    else:
        assert set(data) == {"meta", "results"} and data["meta"]["returned"] == len(data["results"])
        assert data["results"] or data["meta"]["note"]
    data["asked"] = asked
    return data


def check_failures(url: str, *args: str) -> None:
    """Blocked, limited, down, missing, cut short and foreign pages are errors, never an empty answer."""
    fail = base.nzfetch
    invoke(*args, replies={url: fail.Blocked("HTTP 403")}, expected=4)
    challenge = b'<html><head><script src="/TSPD/check"></script><noscript>Please enable JavaScript to view the page content.</noscript></head><body></body></html>'
    invoke(*args, replies={url: challenge}, expected=4)
    limited = invoke(*args, replies={url: fail.RateLimited("HTTP 429", retry_after="60")}, expected=4)
    assert limited["error"]["retry_after"] == "60"
    invoke(*args, replies={url: fail.FetchError("timed out")}, expected=5)
    invoke(*args, replies={url: fail.WrongPage("moved")}, expected=6)
    for body in (b"", b"<html><body><h1>Maintenance</h1></body></html>"):
        invoke(*args, replies={url: body}, expected=6)


def live(name: str, *args: str) -> dict | None:
    """One live command. None when the source could not be reached, which a smoke test reports as a skip."""
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print(f"[SKIP] live {name}: {data['error']['message']}")
        return None
    assert code == 0, data
    return data
