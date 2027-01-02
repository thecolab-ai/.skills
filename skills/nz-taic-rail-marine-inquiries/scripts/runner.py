#!/usr/bin/env python3
"""Command-line plumbing: arguments, typed failures and the JSON or text answer."""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from datetime import date
from pathlib import Path
from typing import Any, Callable

from provenance import error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import cli_args  # noqa: E402
import nzfetch  # noqa: E402


class InputError(ValueError):
    """The question cannot be asked as written (exit 2)."""


class Parser(argparse.ArgumentParser):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        kwargs.setdefault("allow_abbrev", False)
        super().__init__(*args, **kwargs)

    def error(self, message: str) -> None:
        raise InputError(message)


class Source:
    """Fetches from the declared hosts and remembers the address in use, for error reports."""

    def __init__(self, url: str, publisher: str, licence: str, hosts: set[str]) -> None:
        self.url, self.publisher, self.licence, self.hosts = url, publisher, licence, hosts

    def bytes(self, url: str, *, max_bytes: int = 8_000_000, timeout: int = 20, same_page: bool = True) -> bytes:
        self.url = url
        return nzfetch.fetch_bytes(url, timeout=timeout, expect_json=False, allowed_hosts=self.hosts,
                                   max_bytes=max_bytes, same_page=same_page)[0]

    def text(self, url: str, **options: Any) -> str:
        return self.bytes(url, **options).decode("utf-8")

    def json(self, url: str, **options: Any) -> Any:
        try:
            return json.loads(self.text(url, **options))
        except json.JSONDecodeError as exc:
            raise ValueError(f"the source did not return JSON: {exc}") from exc

    def meta(self, url: str | None = None, **extra: Any) -> dict[str, Any]:
        latest = extra.pop("latest_data", None)
        return {**provenance(url or self.url, self.publisher, licence=self.licence, latest_data=latest), **extra}


def fold(value: Any) -> str:
    """Text for comparing: case, macrons, punctuation and spacing no longer matter."""
    text = unicodedata.normalize("NFKD", str(value or "")).replace("'", "").replace("\u2019", "")
    text = "".join(c for c in text if not unicodedata.combining(c))
    return " ".join(re.sub(r"[\W_]+", " ", text).casefold().split())


def iso_day(value: str) -> date:
    try:
        if not re.fullmatch(r"\d{4}-\d\d-\d\d", value):
            raise ValueError
        return date.fromisoformat(value)
    except ValueError:
        raise InputError(f"{value!r} is not a date: use YYYY-MM-DD") from None


def settle(results: list, skipped: list[str], cause: Exception | None = None) -> dict[str, Any]:
    """Meta for a complete or partial answer. Nothing found while something went unread is not an answer."""
    if skipped and not results:
        raise cause or ValueError(f"nothing found, but {len(skipped)} could not be read: " + "; ".join(skipped[:10]))
    return {"count": len(results), "partial": bool(skipped), "skipped_count": len(skipped), "skipped": skipped}


def failure(exc: Exception) -> tuple[int, str, str | None]:
    if isinstance(exc, InputError):
        return 2, str(exc), None
    if isinstance(exc, nzfetch.FetchError):
        if isinstance(exc, nzfetch.Blocked):
            code = 4
        else:
            code = 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return code, f"network error: {exc}", exc.retry_after
    return 6, f"source schema changed or unreadable: {exc}", None


def run(parser: Parser, source: Source, answer: Callable, show: Callable, argv: list[str] | None = None,
        feature: Callable | None = None) -> int:
    """Answer one command. ``answer`` returns (results, meta), ``show`` prints them as text.

    ``feature`` turns one result into a GeoJSON feature, for commands with ``--format geojson``."""
    argv = sys.argv[1:] if argv is None else argv
    try:
        args = cli_args.parse(parser, argv)
        results, meta = answer(args, source)
    except (InputError, nzfetch.FetchError, ValueError, KeyError, TypeError, IndexError, AttributeError, RecursionError) as exc:
        code, message, retry = failure(exc)
        if "--json" in argv or any(a.endswith("geojson") for a in argv):
            print(json.dumps(error_envelope(code, message, source.meta(), retry_after=retry), indent=2, ensure_ascii=False))
        else:
            print(f"error: {message}\nsource: {source.url}", file=sys.stderr)
        return code
    if feature and getattr(args, "format", None) == "geojson":
        print(json.dumps(geojson_envelope([feature(r) for r in results], meta), indent=2, ensure_ascii=False))
        return 0
    if args.json:
        print(json.dumps(result_envelope(results, meta), indent=2, ensure_ascii=False))
        return 0
    show(args, results, meta)
    for note in meta.get("warnings", []):
        print(f"Note: {note}")
    if meta.get("skipped"):
        print(f"PARTIAL: {len(meta['skipped'])} left out: " + "; ".join(meta["skipped"]))
    dated = f" | Data dated {meta['latest_data']}" if meta.get("latest_data") else ""
    print(f"Source: {source.publisher} {meta['source_url']}{dated} | Retrieved {meta['retrieved_at']}")
    return 0
