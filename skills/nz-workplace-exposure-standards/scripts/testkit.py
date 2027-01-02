"""Offline harness: run the CLI against saved pages and check every answer's shape (stdlib only)."""
from __future__ import annotations

import io
import json
import re
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Any
from unittest.mock import patch

import cli
import worksafe as ws

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"


def fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def run(argv: list[str], pages: Any, code: int = 0, json_output: bool = True) -> Any:
    """*pages* is one reply for every URL, a {url ending: reply} map, or an exception to raise."""
    def reply(url: str, **options: Any):
        assert options["allowed_hosts"] == {ws.HOST} and options["same_page"] and url.startswith(ws.BASE + "/")
        found = pages
        if isinstance(pages, dict):
            endings = sorted((end for end in pages if url.endswith(end)), key=len)
            assert endings, f"unexpected request {url}"
            found = pages[endings[-1]]
        if isinstance(found, Exception):
            raise found
        return found if isinstance(found, bytes) else found.encode(), "text/html", url

    out, err = io.StringIO(), io.StringIO()
    with patch.object(ws.nzfetch, "fetch_bytes", side_effect=reply), patch.object(ws, "PAUSE", 0), \
            redirect_stdout(out), redirect_stderr(err):
        actual = cli.main([*argv, "--json"] if json_output else argv)
    assert actual == code, (actual, out.getvalue()[:1500], err.getvalue())
    if not json_output:
        return out.getvalue() + err.getvalue()
    data = json.loads(out.getvalue())
    meta = data["meta"]
    assert "status" not in data and meta["source_url"].startswith(ws.BASE) and meta["publisher"] == ws.PUBLISHER
    assert meta["retrieved_at"].endswith("Z") and re.search(r"\+1[23]:00$", meta["retrieved_at_nz"])
    assert isinstance(data["results"], list)
    if code:
        assert not data["results"] and data["error"]["code"] == code
    else:
        assert "error" not in data and meta["returned"] == len(data["results"]) <= meta["matched"]
        assert meta["truncated"] == (meta["returned"] < meta["matched"])
    return data


def check_failures(argv: list[str]) -> None:
    """Blocked, unavailable and changed pages are errors, never empty answers."""
    run(argv, ws.nzfetch.Blocked("challenge"), 4)
    limited = run(argv, ws.nzfetch.RateLimited("HTTP 429", retry_after="30"), 4)
    assert limited["error"]["retry_after"] == "30"
    run(argv, ws.nzfetch.FetchError("timed out"), 5)
    run(argv, ws.nzfetch.UnexpectedReply("HTTP 404"), 6)
    run(argv, "<html><body><p>Maintenance</p></body></html>", 6)
    run(argv, "<html><body>cut off", 6)
    assert "error: network error" in run(argv, ws.nzfetch.FetchError("timed out"), 5, json_output=False)


def with_paging(markup: str, total: int, link: str | None = None) -> str:
    """Set the stated count, and add WorkSafe's Show More button."""
    markup = re.sub(r"Found <strong>\d+</strong>", f"Found <strong>{total}</strong>", markup)
    if link:
        button = f'<button title="Show more results" class="button js-show_more_ajax" data-link="{link}">Show More</button>'
        at = markup.index("</div>", markup.rindex("</article>")) + len("</div>")
        markup = markup[:at] + button + markup[at:]
    return markup


def entries(markup: str) -> list[str]:
    return re.findall(r"<article.*?</article>\n?", markup, re.S)


def with_entries(markup: str, chosen: list[str]) -> str:
    held = entries(markup)
    start = markup.index(held[0])
    end = markup.rindex("</article>") + len("</article>\n")
    return with_paging(markup[:start] + "".join(chosen) + markup[end:], len(chosen))
