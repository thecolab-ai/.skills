"""Offline helpers for the tests: canned replies in place of the network."""
from __future__ import annotations

import io
import json
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
import webpage

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parents[1] / "lib"))
from contract_test import audit_skill  # noqa: E402


def fixture(name: str) -> str:
    return (ROOT / "tests" / "fixtures" / name).read_text(encoding="utf-8")


def call(pages, *argv: str) -> tuple[int, str, str]:
    """Run the CLI with ``pages``: {address: text, bytes or exception}, or one reply for every address."""
    def reply(url, **options):
        assert options["allowed_hosts"] and options["same_page"], options
        body = pages[url] if isinstance(pages, dict) else pages
        if isinstance(body, Exception):
            raise body
        return (body if isinstance(body, bytes) else body.encode()), "text/html", url

    out, err = io.StringIO(), io.StringIO()
    with patch.object(webpage.nzfetch, "fetch_bytes", side_effect=reply), redirect_stdout(out), redirect_stderr(err):
        code = cli.main(list(argv))
    return code, out.getvalue(), err.getvalue()


def ask(pages, *argv: str, code: int = 0) -> dict:
    got, out, err = call(pages, *argv, "--json")
    assert got == code, (got, out[-600:], err)
    assert not err, err
    data = json.loads(out)
    assert data["meta"]["source_url"].startswith("https://") and data["meta"]["publisher"]
    assert data["meta"]["retrieved_at"].endswith("Z") and "status" not in data
    if code:
        assert data["results"] == [] and data["error"]["code"] == code, data
        text_code, text, message = call(pages, *argv)
        assert text_code == code and not text and message.strip(), (text_code, text)
    else:
        assert "error" not in data
        text_code, text, message = call(pages, *argv)
        assert text_code == 0 and data["meta"]["source_url"] in text and not message, (text_code, message)
        assert not data["meta"].get("partial") or "PARTIAL" in text
    return data


def outages(*argv: str) -> None:
    """The failures every source shares: blocked, rate-limited, down, moved, cut short, replaced."""
    fetch = webpage.nzfetch
    ask(fetch.Blocked("HTTP 403"), *argv, code=4)
    limited = ask(fetch.RateLimited("HTTP 429", retry_after="35"), *argv, code=4)
    assert limited["error"]["retry_after"] == "35"
    ask(fetch.FetchError("timed out"), *argv, code=5)
    ask(fetch.UnexpectedReply("HTTP 404"), *argv, code=6)
    ask(fetch.WrongPage("redirected"), *argv, code=6)
    ask("<html><body><main><h1>Half a page", *argv, code=6)
    ask("<html><body><main><h1>Something else</h1></main></body></html>", *argv, code=6)


def contract() -> None:
    report = audit_skill(ROOT)
    print(json.dumps(report, indent=2, ensure_ascii=False))
    assert report["ok"], report


def live(*argv: str) -> dict | None:
    """One live call for the smoke test. None when the source cannot be reached from here."""
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main([*argv, "--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print(f"[SKIP] live {' '.join(argv)}: {data['error']['message']}")
        return None
    assert code == 0, f"[FAIL] live {' '.join(argv)}: {data['error']}"
    return data
