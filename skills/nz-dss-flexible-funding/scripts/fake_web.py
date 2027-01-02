"""An offline stand-in for the website, so tests check the requests as well as the reading."""
from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

import web

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"


def fixture(name):
    return (FIXTURES / name).read_text(encoding="utf-8")


def http_error(status):
    error = web.nzfetch.FetchError(f"HTTP {status}")
    error.status = status
    return error


class Site:
    """Serves saved pages by path and query. `change(address, body)` lets a test break one."""

    def __init__(self, pages, change=None):
        self.pages, self.change, self.calls = pages, change, []

    def __call__(self, url, **options):
        parts = urlsplit(url)
        assert parts.hostname in options["allowed_hosts"] and options["timeout"] <= 30 and options["same_page"]
        address = parts.path + (f"?{parts.query}" if parts.query else "")
        self.calls.append(address)
        if address not in self.pages:
            raise http_error(404)
        body = self.pages[address]
        if self.change:
            body = self.change(address, body)
        if isinstance(body, Exception):
            raise body
        return body


def run(cli, args, site, code=0):
    """Run one command in both output modes and return the JSON answer."""
    def once(argv):
        out, err = io.StringIO(), io.StringIO()
        with patch.object(web.nzfetch, "fetch_text", site), redirect_stdout(out), redirect_stderr(err):
            result = cli.main(argv)
        return result, out.getvalue(), err.getvalue()

    result, out, _ = once([*args, "--json"])
    data = json.loads(out)
    assert result == code, (args, result, data.get("error"), data["meta"].get("warnings"))
    assert "status" not in data and data["meta"]["source_url"] and data["meta"]["retrieved_at"]
    assert (data.get("error") is not None) == bool(code) and (not code or data["results"] == [])
    plain, shown, error = once(args)
    assert plain == code and "Traceback" not in error
    assert (error.strip() if code else shown.strip())
    return data


def failures(cli, args, pages, marker):
    """Blocks, outages, cut-off pages and a page without its main part must all be errors."""
    limited = web.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert run(cli, args, Site(pages, lambda *_: limited), 4)["error"]["retry_after"] == "120"
    for problem, code in ((web.nzfetch.Blocked("HTTP 403"), 4), (web.nzfetch.FetchError("timed out"), 5), (http_error(503), 5), (http_error(404), 6)):
        run(cli, args, Site(pages, lambda *_, problem=problem: problem), code)
    run(cli, args, Site(pages, lambda _, body: body[:len(body) * 2 // 3]), 6)
    assert any(marker in body for body in pages.values())
    run(cli, args, Site(pages, lambda _, body: body.replace(marker, "changed-name")), 6)
    run(cli, args, Site(pages, lambda *_: "<html><body><p>Welcome</p></body></html>"), 6)
