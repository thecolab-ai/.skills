#!/usr/bin/env python3
"""Plumbing for this skill's CLI: arguments, polite fetching, typed errors and one output shape."""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import unicodedata
import zipfile
import zlib
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable
from xml.etree import ElementTree

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import cli_args  # noqa: E402
import nzfetch  # noqa: E402
import nztime  # noqa: E402

TIMEOUT = 20
_last_request = [float("-inf")]


class Fail(Exception):
    """An answer that cannot be given, with the repository exit code that says why."""

    def __init__(self, code: int, message: str, retry_after: str | None = None):
        super().__init__(message)
        self.code, self.retry_after = code, retry_after


class Changed(Fail):
    """The source answered with something this skill no longer understands."""

    def __init__(self, message: str):
        super().__init__(6, f"source format changed: {message}")


class Parser(argparse.ArgumentParser):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault("allow_abbrev", False)
        super().__init__(*args, **kwargs)

    def error(self, message: str) -> None:
        raise Fail(2, message)


@dataclass
class Answer:
    results: list[Any]
    source_url: str
    latest_data: str | None = None
    notes: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    partial: bool = False
    empty: str = "No matching records."
    extra: dict[str, Any] = field(default_factory=dict)


def fetch(url: str, hosts: set[str], *, gap: float = 0.0, missing: str | None = None, **options) -> bytes:
    """One bounded GET. ``gap`` is the pause a site asks for between requests, ``missing`` the message for a 404."""
    wait = _last_request[0] + gap - time.monotonic()
    if gap and wait > 0:
        time.sleep(wait)
    options.setdefault("timeout", TIMEOUT)
    options.setdefault("same_page", True)
    try:
        return nzfetch.fetch_bytes(url, allowed_hosts=hosts, **options)[0]
    except nzfetch.Blocked as exc:
        raise Fail(4, f"network error: blocked: {exc}", exc.retry_after) from exc
    except nzfetch.WrongPage as exc:
        if missing:
            raise Fail(2, missing) from exc
        raise Changed(f"{url} now redirects elsewhere") from exc
    except nzfetch.FetchError as exc:
        if exc.status in (404, 410) and not exc.limited:
            if missing:
                raise Fail(2, missing) from exc
            raise Fail(6, f"source moved: HTTP {exc.status} for {url}") from exc
        raise Fail(5, f"network error: {exc}", exc.retry_after) from exc
    finally:
        _last_request[0] = time.monotonic()


def plain(text: Any) -> str:
    """Text for comparing only: case, accents, macrons, dashes, quotes and extra spaces no longer matter."""
    value = unicodedata.normalize("NFKD", str(text or "").replace("&", " and "))
    value = "".join(c for c in value if not unicodedata.combining(c) and c not in "'’‘`\"“”")
    return " ".join(re.sub(r"[^0-9a-z.%/]+", " ", value.casefold()).split())


def run(parser: Parser, answer: Callable[[argparse.Namespace], Answer], show: Callable[[Any], str],
        *, publisher: str, url: str, licence: str, argv: list[str] | None = None) -> int:
    """Parse, answer, print, and turn every failure into the documented envelope and exit code."""
    argv = sys.argv[1:] if argv is None else argv
    as_json = "--json" in argv
    try:
        args = cli_args.parse(parser, argv)
        got = answer(args)
    except Fail as exc:
        return _failed(exc, as_json, publisher, url, licence)
    except (KeyError, TypeError, ValueError, IndexError, AttributeError, zipfile.BadZipFile, zlib.error,
            ElementTree.ParseError) as exc:
        return _failed(Changed(f"{type(exc).__name__}: {exc}"), as_json, publisher, url, licence)
    meta = provenance(got.source_url, publisher, licence=licence, latest_data=got.latest_data)
    local = datetime.fromisoformat(meta["retrieved_at"].replace("Z", "+00:00")).astimezone(nztime.NZ)
    meta["retrieved_at_nz"] = local.isoformat(timespec="seconds")
    meta.update(got.extra, returned=len(got.results), partial=got.partial or bool(got.skipped),
                skipped_count=len(got.skipped), skipped=got.skipped[:20], notes=got.notes)
    if as_json:
        print(json.dumps(result_envelope(got.results, meta), indent=2, ensure_ascii=False))
        return 0
    print(f"{publisher} | {got.source_url}")
    print(f"Data date: {got.latest_data or 'not stated by the source'} | "
          f"Retrieved {local:%-d %B %Y %-I:%M %p} {local.tzname()}")
    if meta["partial"]:
        print(f"PARTIAL: {len(got.skipped)} record(s) could not be read" if got.skipped else "PARTIAL: see the notes")
        for name in meta["skipped"]:
            print(f"  skipped: {name}")
    print("\n".join(show(row) for row in got.results) if got.results else got.empty)
    for note in got.notes:
        print(f"Note: {note}")
    return 0


def _failed(exc: Fail, as_json: bool, publisher: str, url: str, licence: str) -> int:
    if as_json:
        meta = provenance(url, publisher, licence=licence)
        print(json.dumps(error_envelope(exc.code, str(exc), meta, retry_after=exc.retry_after),
                         indent=2, ensure_ascii=False))
    else:
        print(f"error: {exc}" + (f" (retry after: {exc.retry_after})" if exc.retry_after else ""), file=sys.stderr)
    return exc.code
