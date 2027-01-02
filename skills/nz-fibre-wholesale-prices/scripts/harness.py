#!/usr/bin/env python3
"""Run the command line against saved pages instead of the network."""
from __future__ import annotations

import contextlib
import gzip
import io
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any
from unittest import mock

import cli
import support

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"


def zipped(name: str, *changes: tuple[str, str]) -> bytes:
    """A saved CSV as the gzip file the source serves, after any replacements. Each must hit something."""
    raw = (FIXTURES / name).read_text(encoding="utf-8")
    for old, new in changes:
        assert old in raw, old
        raw = raw.replace(old, new)
    return gzip.compress(raw.encode())


def part(body: bytes, options: dict[str, Any]) -> bytes:
    """What a server sends for a Range header."""
    wanted = (options.get("headers") or {}).get("Range")
    if not wanted:
        return body
    first, last = wanted.removeprefix("bytes=").split("-")
    return body[int(first):int(last) + 1] if first else body[-int(last):]


def offline(pages: dict[str, Any], *arguments: str) -> tuple[int, dict[str, Any]]:
    """(exit code, JSON answer). `pages` maps an address, or the end of one, to a body or an error to raise."""
    def fake(url: str, **options: Any) -> bytes:
        for ending, body in pages.items():
            if url.endswith(ending):
                if isinstance(body, Exception):
                    raise body
                return part(body, options)
        raise AssertionError(f"unexpected request: {url}")

    out = io.StringIO()
    with tempfile.TemporaryDirectory() as folder, mock.patch.dict(os.environ, {"XDG_CACHE_HOME": folder}), \
            mock.patch.object(support, "fetch", fake), contextlib.redirect_stdout(out):
        code = cli.main([*arguments, "--json"])
    return code, json.loads(out.getvalue())


def text(pages: dict[str, Any], *arguments: str) -> str:
    """The plain answer that a person sees."""
    def fake(url: str, **options: Any) -> bytes:
        return next(part(body, options) for ending, body in pages.items() if url.endswith(ending))

    out = io.StringIO()
    with tempfile.TemporaryDirectory() as folder, mock.patch.dict(os.environ, {"XDG_CACHE_HOME": folder}), \
            mock.patch.object(support, "fetch", fake), contextlib.redirect_stdout(out):
        assert cli.main(list(arguments)) == 0
    return out.getvalue()


def check(name: str, condition: bool, detail: Any = "") -> None:
    if not condition:
        print(f"[FAIL] {name}: {str(detail)[:1500]}", file=sys.stderr)
        raise AssertionError(name)
    print(f"[PASS] {name}")
