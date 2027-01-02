"""Command-line plumbing for this skill: arguments, fetching, errors and output."""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import cli_args  # noqa: E402
import nzfetch  # noqa: E402


class InputError(ValueError):
    """The question cannot be answered as asked: exit 2."""


class SourceError(ValueError):
    """The source answered, but not in the form this skill can trust: exit 6."""


class Parser(argparse.ArgumentParser):
    def __init__(self, *args, **options) -> None:
        super().__init__(*args, **{"allow_abbrev": False, **options})

    def error(self, message: str) -> None:
        raise InputError(message)


class Answer:
    """What a command returns: the records, and what a reader needs to know about them."""

    def __init__(self, url: str, results: list, *, retrieved_at: str, latest_data: str | None = None,
                 warnings: list[str] | None = None, skipped: list[str] | None = None, matched: int | None = None,
                 **extra) -> None:
        self.url, self.results, self.retrieved_at, self.latest_data = url, results, retrieved_at, latest_data
        self.warnings, self.skipped = list(warnings or []), list(skipped or [])
        self.matched = len(results) if matched is None else matched
        self.extra = extra


def plain(text) -> str:
    """Text for comparing only: case, macrons, quotes, dashes and odd spaces do not matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036]", "", html.unescape(str(text or "")))
    text = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def tidy(text) -> str:
    """Published wording with odd spaces and line breaks made ordinary."""
    return " ".join(str(text).replace("\u200b", "").split())


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def fetch(url: str, hosts: set[str], max_bytes: int, *, timeout: int = 30) -> tuple[bytes, str]:
    """The body of a page or file, and when it was fetched."""
    body, _, _ = nzfetch.fetch_bytes(url, timeout=timeout, allowed_hosts=hosts, max_bytes=max_bytes, same_page=True)
    return body, now()


def number(value: float) -> int | float:
    """A stored number without floating-point noise (12 significant digits)."""
    value = float(f"{value:.12g}")
    return int(value) if value.is_integer() and abs(value) < 1e15 else value


def run(argv: list[str], build, *, publisher: str, licence: str | None, source_url: str, show) -> int:
    """Parse, answer and print. `build` returns the parser; each command sets `handler`; `show` prints one record."""
    as_json = "--json" in argv
    try:
        args = cli_args.parse(build(), argv)
        answer = args.handler(args)
        meta = provenance(answer.url, publisher, licence=licence, latest_data=answer.latest_data, retrieved_at=answer.retrieved_at)
        meta.update(matched=answer.matched, returned=len(answer.results), partial=bool(answer.skipped),
                    skipped_count=len(answer.skipped), skipped=answer.skipped, warnings=answer.warnings, **answer.extra)
        payload = result_envelope(answer.results, meta)
    except (InputError, SourceError, nzfetch.FetchError) as exc:
        if isinstance(exc, InputError):
            code, message = 2, str(exc)
        elif isinstance(exc, SourceError):
            code, message = 6, f"the source's format was not as expected: {exc}"
        elif isinstance(exc, nzfetch.Blocked):
            code, message = 4, f"network error: blocked: {exc}"
        elif isinstance(exc, nzfetch.UnexpectedReply):
            code, message = 6, f"unexpected source response: {exc}"
        elif getattr(exc, "status", None) in (404, 410):
            code, message = 6, f"the source address is gone: {exc}"
        else:
            code, message = 5, f"network error: {exc}"
        payload = error_envelope(code, message, provenance(source_url, publisher), retry_after=getattr(exc, "retry_after", None))
    except nzfetch.WrongPage as exc:
        payload = error_envelope(6, f"the source sent a different page: {exc}", provenance(source_url, publisher))
    try:
        if as_json:
            print(json.dumps(payload, indent=2, ensure_ascii=False))
        elif "error" in payload:
            print(f"error: {payload['error']['message']}", file=sys.stderr)
        else:
            print_text(payload, show)
        sys.stdout.flush()
    except BrokenPipeError:
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
    return payload.get("error", {}).get("code", 0)


def print_text(payload: dict, show) -> None:
    meta = payload["meta"]
    for record in payload["results"]:
        print(show(record))
    if not payload["results"]:
        print("No matching records.")
    print()
    count = f"{meta['returned']} of {meta['matched']} matching records"
    print(count + (f"; latest data {meta['latest_data']}" if meta.get("latest_data") else ""))
    if meta["partial"]:
        print(f"PARTIAL: {meta['skipped_count']} skipped: {'; '.join(meta['skipped'])}")
    for warning in meta["warnings"]:
        print(f"Note: {warning}")
    print(f"Source: {meta['publisher']}, {meta['source_url']} (retrieved {meta['retrieved_at']})")
