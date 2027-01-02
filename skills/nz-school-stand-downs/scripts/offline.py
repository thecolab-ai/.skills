#!/usr/bin/env python3
"""Offline harness and the checks every Figure.NZ skill shares. No test here touches the network."""
from __future__ import annotations

import contextlib
import copy
import io
import json
import os
import tempfile
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

import cli
import figurenz
import nzfetch
from figurenz import SkillError
from fixture_workbook import build

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
SEARCH = json.loads((FIXTURES / "search.json").read_text(encoding="utf-8"))
TODAY = date(2026, 12, 30)


def fixture(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def search_page(items: list[dict[str, Any]]) -> bytes:
    head = "<script>app.render_search_results(document.getElementById('search-results'), {\n            results: "
    return f"<!DOCTYPE html><html>{head}{json.dumps(items)},\n public_api_url: '',</script></html>".encode()


def ask(argv: list[str], books: Any, *, search: Any = None, today: date = TODAY) -> tuple[int, dict[str, Any], list[str]]:
    """Run the real CLI with figure.nz replaced: (exit code, JSON, addresses asked for).

    books is the reply to every workbook request: sheets, raw bytes, an error, or a function of the address.
    """
    asked: list[str] = []

    def fake(url: str) -> bytes:
        asked.append(url)
        assert url.startswith(figurenz.ROOT), url
        reply = (SEARCH if search is None else search) if "/search/" in url else books
        if callable(reply):
            reply = reply(url)
        if isinstance(reply, Exception):
            raise reply
        if isinstance(reply, bytes):
            return reply
        return search_page(reply) if isinstance(reply, list) else build(reply)

    saved = figurenz.fetch_url, figurenz.today, os.environ.get("XDG_CACHE_HOME")
    out = io.StringIO()
    with tempfile.TemporaryDirectory() as folder:
        figurenz.fetch_url, figurenz.today = fake, lambda: today
        os.environ["XDG_CACHE_HOME"] = folder
        try:
            with contextlib.redirect_stdout(out):
                code = cli.main([*argv, "--json"])
        finally:
            figurenz.fetch_url, figurenz.today = saved[:2]
            if saved[2] is None:
                del os.environ["XDG_CACHE_HOME"]
            else:
                os.environ["XDG_CACHE_HOME"] = saved[2]
    return code, json.loads(out.getvalue()), asked


def rows(argv: list[str], books: Any, **options: Any) -> list[dict[str, Any]]:
    code, payload, _ = ask(argv, books, **options)
    assert code == 0, payload
    assert set(payload) == {"meta", "results"}, sorted(payload)
    return payload["results"]


def fails(code: int, words: str, argv: list[str], books: Any, **options: Any) -> None:
    got, payload, _ = ask(argv, books, **options)
    assert got == code and payload["results"] == [], (got, payload)
    assert words in payload["error"]["message"], payload["error"]


def warnings(argv: list[str], books: Any, **options: Any) -> str:
    return " ".join(ask(argv, books, **options)[1]["meta"].get("warnings", []))


def common_checks(argv: list[str], books: dict[str, Any] | bytes, stale_on: date) -> list[Callable[[], None]]:
    """Checks for one ordinary command and its workbook fixture."""

    def provenance_is_complete() -> None:
        code, payload, asked = ask(argv, books)
        meta = payload["meta"]
        assert code == 0 and payload["results"], payload
        assert meta["source_url"] == f"https://figure.nz/table/{SEARCH[0]['url_slug']}", meta
        assert meta["retrieved_at"].endswith("Z") and meta["latest_data"] and meta["licence"] and meta["publisher"]
        assert meta["edition"] == SEARCH[0]["dataset"]["name"] and meta["released"]
        assert len(asked) == 2 and asked[1] == meta["source_url"] + "/download-source-dataset", asked

    def a_newer_edition_is_followed() -> None:
        newer = copy.deepcopy(SEARCH[0])
        year = max(figurenz.YEAR.findall(newer["title"]))
        newer["title"], newer["url_slug"] = newer["title"].replace(year, str(int(year) + 1)), "NewEdition000001"
        for order in ([*SEARCH, newer], [newer, *SEARCH]):
            assert ask(argv, books, search=order)[1]["meta"]["source_url"].endswith("/NewEdition000001")

    def a_failed_lookup_is_admitted() -> None:
        for reply in ([], SkillError(5, "network error: HTTP 503"), b"<html>changed</html>"):
            code, payload, _ = ask(argv, books, search=reply)
            assert code == 0 and payload["results"], payload
            assert "Could not confirm this is the newest edition" in payload["meta"]["warnings"][0], payload["meta"]

    def outages_and_changes_are_errors() -> None:
        fails(5, "network error", argv, SkillError(5, "network error: HTTP 503"))
        fails(4, "blocked", argv, SkillError(4, "network error: blocked: challenge"))
        if isinstance(books, bytes):
            fails(6, "source schema changed", argv, b"<html>Service page</html>")
            fails(6, "source schema changed", argv, b"")
            return
        fails(6, "not an .xlsx", argv, b"<html>Service page</html>")
        fails(6, "could not be read", argv, build(books)[:-200])
        fails(6, "worksheet", argv, {"Other sheet": [["x", 1]]})

    def old_data_is_flagged() -> None:
        assert "STALE" not in warnings(argv, books, today=date.fromisoformat(ask(argv, books)[1]["meta"]["latest_data"]))
        assert "STALE" in warnings(argv, books, today=stale_on)

    def short_lists_are_marked() -> None:
        everything = rows([*argv, "--year", "all"], books)
        assert len(everything) > 1
        code, payload, _ = ask([*argv, "--year", "all", "--limit", "1"], books)
        assert code == 0 and len(payload["results"]) == 1 and payload["meta"]["truncated"] is True
        assert payload["meta"]["rows_matched"] == len(everything) and "PARTIAL" in " ".join(payload["meta"]["warnings"])

    def bad_years_are_refused() -> None:
        fails(2, "covers", [*argv, "--year", "1900"], books)
        fails(2, "backwards", [*argv, "--year", "2020-2010"], books)
        fails(2, "must be latest", [*argv, "--year", "last"], books)
        fails(2, "empty value", [*argv, "--year="], books)

    def text_output_works() -> None:
        out = io.StringIO()
        meta: dict[str, Any] = {}
        payload = ask(argv, books)[1]
        meta.update(payload["meta"])
        with contextlib.redirect_stdout(out):
            figurenz.print_human(meta, payload["results"])
        assert "source url: https://figure.nz/table/" in out.getvalue() and "retrieved at" in out.getvalue()

    def passing_503s_are_retried() -> None:
        saved = figurenz.nzfetch.fetch_bytes, figurenz._pace
        calls: list[int] = []

        def flaky(url: str, **_: Any) -> tuple[bytes, str, str]:
            calls.append(1)
            if len(calls) < 3:
                failure = nzfetch.FetchError("HTTP 503 from figure.nz")
                failure.status = 503
                raise failure
            return b"ok", "", url

        def gone(url: str, **_: Any) -> tuple[bytes, str, str]:
            raise nzfetch.UnexpectedReply("HTTP 404 from figure.nz")

        figurenz.nzfetch.fetch_bytes, figurenz._pace = flaky, lambda: None
        try:
            assert figurenz.fetch_url(figurenz.ROOT) == b"ok" and len(calls) == 3
            figurenz.nzfetch.fetch_bytes = gone
            try:
                figurenz.fetch_url(figurenz.ROOT)
            except SkillError as exc:
                assert exc.code == 6 and "404" in str(exc)
            else:
                raise AssertionError("a missing file was accepted")
        finally:
            figurenz.nzfetch.fetch_bytes, figurenz._pace = saved

    return [
        provenance_is_complete, a_newer_edition_is_followed, a_failed_lookup_is_admitted, outages_and_changes_are_errors,
        old_data_is_flagged, short_lists_are_marked, bad_years_are_refused, text_output_works, passing_503s_are_retried,
    ]
