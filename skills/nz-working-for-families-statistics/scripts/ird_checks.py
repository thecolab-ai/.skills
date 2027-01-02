#!/usr/bin/env python3
"""Offline checks shared by the tests of a skill that reads Inland Revenue workbooks."""
from __future__ import annotations

import io
import json
import os
import re
import tempfile
from contextlib import redirect_stderr, redirect_stdout
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

import cli
import tablekit
import xlsx_fixture

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
nzfetch = tablekit.nzfetch


def down(status: int = 503, wait: str | None = None) -> nzfetch.FetchError:
    failure = nzfetch.FetchError(f"HTTP {status} from https://www.ird.govt.nz/")
    failure.status, failure.retry_after = status, wait
    return failure


def stored() -> dict[str, bytes]:
    """The saved workbooks by file name, rebuilt from their cells."""
    return {path.stem + ".xlsx": xlsx_fixture.make(xlsx_fixture.load(path)) for path in FIXTURES.glob("*.json") if path.stem != "contract"}


def changed(name: str, sheet: str, cells: dict[str, str | None], hidden: tuple[str, ...] = ()) -> "Source":
    """The saved workbooks with some cells altered, or removed where the value is None."""
    book = xlsx_fixture.load(FIXTURES / name.replace(".xlsx", ".json"))
    book[sheet] = {key: text for key, text in {**book[sheet], **cells}.items() if text is not None}
    return Source({**stored(), name: xlsx_fixture.make(book, hidden)})


class Source:
    """Stands in for www.ird.govt.nz."""

    def __init__(self, files: dict[str, object]) -> None:
        self.files, self.asked = files, []

    def fetch(self, url: str, **options):
        assert options["allowed_hosts"] == {"www.ird.govt.nz"} and options["timeout"] and options["max_bytes"]
        self.asked.append(url)
        reply = self.files[url.rsplit("/", 1)[1]]
        if isinstance(reply, Exception):
            raise reply
        return reply, "", url


def ask(*args: str, source: Source | None = None, expected: int = 0, cache: str | None = None, later: timedelta = timedelta(0),
        text: bool = False):
    """Run the CLI against the stand-in source and return its JSON (or its text)."""
    source = source or Source(stored())
    out, err = io.StringIO(), io.StringIO()
    now = tablekit.utc_now() + later
    with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {"XDG_CACHE_HOME": cache or folder}), \
            patch.object(nzfetch, "fetch_bytes", source.fetch), patch.object(tablekit.time, "sleep", lambda _: None), \
            patch.object(tablekit, "utc_now", lambda: now), redirect_stdout(out), redirect_stderr(err):
        code = cli.main([*args] if text else [*args, "--json"])
    assert code == expected, (args, code, out.getvalue()[:1500], err.getvalue()[:1500])
    if text:
        return out.getvalue() + err.getvalue()
    assert not err.getvalue(), err.getvalue()
    reply = json.loads(out.getvalue())
    assert "status" not in reply and isinstance(reply["results"], list)
    meta = reply["meta"]
    assert meta["source_url"].startswith("https://www.ird.govt.nz/") and meta["publisher"] == "Inland Revenue" and "CC BY 4.0" in meta["licence"]
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", meta["retrieved_at"]), meta["retrieved_at"]
    if expected:
        assert reply["results"] == [] and reply["error"]["code"] == expected
    else:
        assert meta["latest_data"] and "error" not in reply and isinstance(meta["partial"], bool)
    return reply


def source_checks(question: tuple[str, ...], name: str) -> None:
    """How the skill fails, and uses a saved copy, when workbook `name` cannot be read."""
    good = stored()[name]
    usual = ask(*question)
    assert usual["results"] and not usual["meta"]["partial"], usual["meta"]
    assert "Source: Inland Revenue" in ask(*question, text=True)

    def other(reply: object) -> Source:
        return Source({**stored(), name: reply})

    assert ask(*question, source=other(down()), expected=5)["error"]["type"] == "upstream_unavailable"
    assert ask(*question, source=other(down(503, "600")), expected=5)["error"]["retry_after"]
    ask(*question, source=other(nzfetch.Blocked("HTTP 403")), expected=4)
    ask(*question, source=other(nzfetch.RateLimited("HTTP 429", retry_after="60")), expected=4)
    for bad in (b"<html>Sorry</html>", b"", good[:len(good) // 3]):
        ask(*question, source=other(bad), expected=6)
    with tempfile.TemporaryDirectory() as folder:
        ask(*question, cache=folder)
        again = Source({})
        ask(*question, source=again, cache=folder, later=timedelta(hours=1))
        assert not again.asked
        saved = ask(*question, source=other(down()), cache=folder, later=timedelta(days=3))
        assert saved["results"] == usual["results"] and "copy retrieved at" in " ".join(saved["meta"]["warnings"])
        ask(*question, source=other(down()), cache=folder, later=timedelta(days=40), expected=5)
    with patch.object(tablekit, "new_zealand_today", lambda: date(2035, 1, 1)):
        assert "later release" in " ".join(ask(*question)["meta"]["warnings"])
    for wrong in (["--limit", "0"], ["--limit", "5000"], ["--offset", "-1"], ["--offset", "99999"], ["--nonsense"]):
        ask(*question, *wrong, expected=2)
