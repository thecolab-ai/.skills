"""Fetching, errors, name matching and output shared by this skill's commands."""
from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import os
import re
import sys
import unicodedata
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import cli_args  # noqa: E402
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

from provenance import error_envelope, provenance, result_envelope  # noqa: E402

HOSTS = {"www.hud.govt.nz"}


class Problem(Exception):
    """A failure with its exit code: 2 bad input, 4 blocked, 5 unavailable, 6 source changed."""

    def __init__(self, code: int, message: str, url: str | None = None, retry_after: str | None = None):
        super().__init__(message)
        self.code, self.url, self.retry_after = code, url, retry_after


def refuse(message: str) -> Problem:
    return Problem(2, message)


def changed(message: str, url: str | None = None) -> Problem:
    return Problem(6, f"source format changed: {message}", url)


class Parser(argparse.ArgumentParser):
    def __init__(self, *args: Any, **kwargs: Any):
        super().__init__(*args, allow_abbrev=False, **kwargs)

    def error(self, message: str) -> None:
        raise refuse(message)


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def fetch(url: str, *, timeout: int = 30, accept: str = "*/*") -> bytes:
    """One GET to a declared host. A redirect to another page is an error, not an answer."""
    try:
        return nzfetch.fetch_bytes(url, timeout=timeout, accept=accept, allowed_hosts=HOSTS, same_page=True, expect_json=False)[0]
    except nzfetch.Blocked as exc:
        raise Problem(4, f"network error: blocked: {exc}", url, getattr(exc, "retry_after", None)) from exc
    except nzfetch.UnexpectedReply as exc:
        raise Problem(6, f"source format changed: {exc}", url) from exc
    except nzfetch.FetchError as exc:
        raise Problem(5, f"network error: {exc}", url, getattr(exc, "retry_after", None)) from exc
    except ValueError as exc:  # nzfetch.WrongPage: redirected somewhere else
        raise changed(str(exc), url) from exc


def fetch_page(url: str) -> str:
    text = fetch(url, accept="text/html,application/xhtml+xml").decode("utf-8", errors="strict")
    if "</html>" not in text[-2000:].lower():
        raise Problem(5, "network error: the page arrived incomplete", url)
    return text


def fetch_file(url: str) -> bytes:
    """Download a ministry file. Its ?m= value is the SHA-1 of the file, which proves the download is whole."""
    body = fetch(url, timeout=120)
    token = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query).get("m", [""])[0]
    if re.fullmatch(r"[0-9a-f]{40}", token) and hashlib.sha1(body, usedforsecurity=False).hexdigest() != token:
        raise Problem(5, "network error: the downloaded file does not match the checksum in its link", url)
    return body


def modified(page: str) -> str | None:
    """The date the publisher last changed the page, from the page's own metadata, or None if it states none."""
    dates = set(re.findall(r'"dateModified"\s*:\s*"(\d{4}-\d{2}-\d{2})[ T"]', page))
    return dates.pop() if len(dates) == 1 else None


def fold(value: Any) -> str:
    """Compare names without case, macrons, punctuation or repeated spaces."""
    text = unicodedata.normalize("NFKD", str(value or "").replace("’", "'"))
    text = "".join(char for char in text if not unicodedata.combining(char)).casefold()
    return re.sub(r"\s+", " ", re.sub(r"[^\w&/+]+", " ", text.replace("'", ""))).strip()


def suggestions(wanted: str, names: list[str]) -> str:
    folded = {fold(name): name for name in names}
    near = [folded[key] for key in folded if fold(wanted) in key][:5]
    near += [folded[key] for key in difflib.get_close_matches(fold(wanted), folded, n=5) if folded[key] not in near]
    return f" Close names: {', '.join(near[:6])}." if near else ""


def envelope(results: list[Any], *, url: str, publisher: str, licence: str, retrieved_at: str, latest: str | None = None,
             warnings: list[str] | None = None, skipped: list[Any] | None = None, **extra: Any) -> dict[str, Any]:
    """Results with where they came from. Skipped records make the answer partial, and are named."""
    meta: dict[str, Any] = provenance(url, publisher, licence=licence, latest_data=latest, retrieved_at=retrieved_at)
    meta.update({key: value for key, value in extra.items() if value is not None})
    meta["returned"] = len(results)
    meta["partial"] = bool(skipped) or bool(extra.get("partial"))
    warnings = list(warnings or [])
    if skipped:
        meta["skipped"] = skipped
        warnings.insert(0, f"INCOMPLETE: {len(skipped)} source record(s) could not be read and are left out; meta.skipped names them.")
    meta["warnings"] = warnings
    return result_envelope(results, meta)


def run(name: str, parser: Parser, handle: Callable[[argparse.Namespace], dict], show: Callable[[argparse.Namespace, dict], None],
        argv: list[str] | None, *, source_url: str, publisher: str) -> int:
    argv = sys.argv[1:] if argv is None else argv
    try:
        args = cli_args.parse(parser, argv)
        payload = handle(args)
    except Problem as exc:
        if "--json" in argv:
            meta = provenance(exc.url or source_url, publisher)
            print(json.dumps(error_envelope(exc.code, str(exc), meta, retry_after=exc.retry_after), indent=2, ensure_ascii=False))
        else:
            wait = f" (retry after: {exc.retry_after})" if exc.retry_after else ""
            print(f"{name}: {exc}{wait}", file=sys.stderr)
        return exc.code
    if args.json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    try:
        show(args, payload)
        meta = payload["meta"]
        for warning in meta["warnings"]:
            print(f"Note: {warning}")
        print(f"Source: {meta['source_url']}")
        print(f"Data to {meta.get('latest_data', 'an unstated date')}; retrieved {meta['retrieved_at']}; {meta['licence']}", flush=True)
    except BrokenPipeError:  # the reader, such as head, stopped early
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
    return 0
