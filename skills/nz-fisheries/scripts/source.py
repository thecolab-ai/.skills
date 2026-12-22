#!/usr/bin/env python3
"""Fetching, caching, output and exit codes shared by this skill's commands."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from provenance import error_envelope, provenance, result_envelope  # noqa: E402

SKILL = Path(__file__).resolve().parents[1].name


class SkillError(Exception):
    """A clear failure. Codes follow docs/contracts.md."""

    def __init__(self, code: int, message: str, retry_after: str | None = None):
        super().__init__(message)
        self.code, self.retry_after = code, retry_after


class Page(NamedTuple):
    body: bytes
    retrieved_at: str
    content_type: str = ""


class Answer(NamedTuple):
    """What a command returns. `notes` are caveats the reader must see."""

    results: list
    source_url: str
    retrieved_at: str
    latest_data: str | None = None
    notes: tuple = ()
    extra: dict = {}
    licence: str | None = None
    publisher: str | None = None


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _cache_file(key: str) -> Path:
    base = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
    return Path(base) / "thecolab-skills" / SKILL / hashlib.sha256(key.encode()).hexdigest()


def fetch(url: str, *, hosts: tuple, cache_key: str | None = None, max_age: float | None = None, **kwargs: Any) -> Page:
    """Fetch one public URL. A cached copy keeps its original retrieval time."""
    path = _cache_file(cache_key) if cache_key else None
    if path:
        try:
            head, body = path.read_bytes().split(b"\n", 1)
            saved = json.loads(head)
            age = (datetime.now(timezone.utc) - datetime.fromisoformat(saved["retrieved_at"].replace("Z", "+00:00"))).total_seconds()
            if hashlib.sha256(body).hexdigest() == saved["sha256"] and (max_age is None or 0 <= age < max_age):
                return Page(body, saved["retrieved_at"], saved["content_type"])
        except (OSError, ValueError, KeyError, TypeError):
            pass
    try:
        body, content_type, _final = nzfetch.fetch_bytes(url, allowed_hosts=hosts, **{"timeout": 30, "expect_json": False, **kwargs})
    except nzfetch.RateLimited as exc:
        raise SkillError(4, f"network error: rate-limited: {exc}", exc.retry_after) from exc
    except nzfetch.Blocked as exc:
        raise SkillError(4, f"network error: {exc}") from exc
    except nzfetch.FetchError as exc:
        raise SkillError(5, f"network error: {exc}") from exc
    if not body.strip():
        raise SkillError(5, "network error: upstream unavailable: the source returned an empty response")
    return Page(body, utc_now(), content_type)


def remember(cache_key: str, page: Page) -> None:
    """Cache a page only after its content has been parsed successfully."""
    path = _cache_file(cache_key)
    head = {"retrieved_at": page.retrieved_at, "content_type": page.content_type, "sha256": hashlib.sha256(page.body).hexdigest()}
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
            handle.write(json.dumps(head).encode() + b"\n" + page.body)
        os.replace(handle.name, path)
    except OSError:
        pass  # the cache is an optimisation only


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


def positive(value: str) -> int:
    if not value.isdigit() or int(value) < 1:
        raise argparse.ArgumentTypeError("must be a whole number of 1 or more")
    return int(value)


def _show(value: Any, indent: int = 0) -> None:
    pad = "  " * indent
    for key, item in value.items():
        if isinstance(item, dict) and item:
            print(f"{pad}{key}:")
            _show(item, indent + 1)
        elif isinstance(item, list) and item:
            print(f"{pad}{key}:")
            for entry in item:
                if isinstance(entry, dict):
                    _show(entry, indent + 1)
                    print()
                else:
                    print(f"{pad}  {entry}")
        else:
            print(f"{pad}{key}: {'not available' if item is None else 'none' if item in ([], {}) else item}")


def run(parser: argparse.ArgumentParser, source_url: str, publisher: str, licence: str, argv: list | None = None) -> int:
    """Parse arguments, run the chosen command and print one result."""
    argv = sys.argv[1:] if argv is None else argv
    as_json = "--json" in argv
    try:
        args = parser.parse_args(argv)
        command: Callable[[argparse.Namespace], Answer] = args.run
        answer = command(args)
        if not answer.retrieved_at:
            raise SkillError(6, "the result has no retrieval time")
        meta: dict[str, Any] = provenance(answer.source_url, answer.publisher or publisher, licence=answer.licence or licence, latest_data=answer.latest_data, retrieved_at=answer.retrieved_at)
        meta.update(answer.extra)
        if answer.notes:
            meta["notes"] = list(answer.notes)
        if as_json:
            print(json.dumps(result_envelope(answer.results, meta), indent=2, ensure_ascii=False))
        else:
            for record in answer.results:
                _show(record)
                print()
            if not answer.results:
                print("No matching records.\n")
            _show(meta)
        return 0
    except (InputError, SkillError) as exc:
        code = exc.code if isinstance(exc, SkillError) else 2
        retry = exc.retry_after if isinstance(exc, SkillError) else None
        if as_json:
            print(json.dumps(error_envelope(code, str(exc), provenance(source_url, publisher), retry_after=retry), indent=2, ensure_ascii=False))
        else:
            print(f"{SKILL}: {exc}" + (f" (retry after {retry})" if retry else ""), file=sys.stderr)
        return code
