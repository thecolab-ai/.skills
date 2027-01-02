#!/usr/bin/env python3
"""Command frame for this skill: one fetch policy, one output envelope, stable exit codes."""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import cli_args  # noqa: E402
import nzfetch  # noqa: E402

from provenance import error_envelope, provenance, result_envelope  # noqa: E402


class Fail(Exception):
    """An answer that cannot be given. Codes follow docs/contracts.md."""

    def __init__(self, code: int, message: str, retry_after: str | None = None):
        super().__init__(message)
        self.code, self.retry_after = code, retry_after


class Reply(NamedTuple):
    body: bytes
    url: str
    retrieved_at: str

    @property
    def text(self) -> str:
        return self.body.decode("utf-8-sig", "replace")


class Answer(NamedTuple):
    results: list
    meta: dict[str, Any]


class Parser(argparse.ArgumentParser):
    def __init__(self, *args: Any, **kwargs: Any):
        kwargs.setdefault("allow_abbrev", False)
        super().__init__(*args, **kwargs)

    def error(self, message: str) -> None:
        raise Fail(2, message)


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def get(url: str, hosts: Iterable[str], *, json_body: bool = False, max_bytes: int = 30_000_000,
        timeout: int = 20) -> Reply:
    """Fetch one public address. Blocks, outages and changed addresses get different exit codes."""
    try:
        body, _, final = nzfetch.fetch_bytes(
            url, allowed_hosts=set(hosts), timeout=timeout, max_bytes=max_bytes, expect_json=json_body,
            accept="application/json,*/*" if json_body else "*/*", same_page=True)
    except nzfetch.Blocked as exc:
        raise Fail(4, f"network error: blocked or rate limited: {exc}", exc.retry_after) from exc
    except nzfetch.WrongPage as exc:
        raise Fail(6, f"the source sent a different page: {exc}") from exc
    except nzfetch.FetchError as exc:
        if exc.status in (404, 410) and not exc.limited:
            raise Fail(6, f"the source address no longer exists (HTTP {exc.status}): {url}") from exc
        if exc.refused_redirect or isinstance(exc, (nzfetch.UnexpectedReply, nzfetch.ResponseTooLarge)):
            raise Fail(6, f"the source answered unexpectedly: {exc}", exc.retry_after) from exc
        raise Fail(5, f"network error: {exc}", exc.retry_after) from exc
    return Reply(body, final, now_utc())


def get_json(url: str, hosts: Iterable[str], **options: Any) -> tuple[Any, Reply]:
    reply = get(url, hosts, json_body=True, **options)
    try:
        return json.loads(reply.text), reply
    except ValueError as exc:
        raise Fail(6, f"the source did not return valid JSON: {url}") from exc


def plain(text: Any) -> str:
    """Text for comparing: case, macrons, punctuation and spacing no longer matter."""
    text = unicodedata.normalize("NFKD", str(text or ""))
    text = "".join(c for c in text if not unicodedata.combining(c)).casefold()
    return " ".join(re.sub(r"[^a-z0-9+]+", " ", text).split())


def has_words(wanted: str, *fields: Any) -> bool:
    """True when every word asked for starts a word of the fields."""
    words = plain(" ".join(str(f or "") for f in fields)).split()
    return all(any(word.startswith(part) for word in words) for part in plain(wanted).split())


def run(parser: Parser, handler: Callable[[argparse.Namespace], Answer], show: Callable[[Answer], Iterable[str]],
        source: tuple[str, str, str | None], argv: list[str] | None = None) -> int:
    """Parse, answer, print. JSON goes to stdout even for errors; text errors go to stderr."""
    argv = sys.argv[1:] if argv is None else argv
    url, publisher, licence = source
    try:
        args = cli_args.parse(parser, argv)
        answer = handler(args)
    except Fail as exc:
        if "--json" in argv:
            meta = provenance(url, publisher, licence=licence)
            print(json.dumps(error_envelope(exc.code, str(exc), meta, retry_after=exc.retry_after),
                             indent=2, ensure_ascii=False))
        else:
            wait = f" (retry after: {exc.retry_after})" if exc.retry_after else ""
            print(f"error: {exc}{wait}", file=sys.stderr)
        return exc.code
    extra = dict(answer.meta)
    meta = provenance(extra.pop("source_url", url), publisher, licence=licence,
                      latest_data=extra.pop("latest_data", None), retrieved_at=extra.pop("retrieved_at", None))
    meta.update(extra)
    if args.json:
        print(json.dumps(result_envelope(answer.results, meta), indent=2, ensure_ascii=False, allow_nan=False))
        return 0
    for line in show(Answer(answer.results, meta)):
        print(line)
    print()
    if meta.get("partial"):
        print("PARTIAL ANSWER. " + "; ".join(meta.get("skipped_reasons") or ["see the notes"]))
    for note in meta.get("notes", []):
        print(f"Note: {note}")
    if meta.get("latest_data"):
        print(f"Latest data: {meta['latest_data']}")
    print(f"Source: {publisher}, {meta['source_url']} (retrieved {meta['retrieved_at']})")
    return 0
