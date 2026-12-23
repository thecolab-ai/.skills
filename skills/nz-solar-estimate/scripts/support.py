#!/usr/bin/env python3
"""Fetch, parse and print helpers for this skill (standard library only)."""
from __future__ import annotations

import argparse
import csv
import io
import json
import math
import pathlib
import sys
import unicodedata
from datetime import date
from typing import Any, Callable, Iterable

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402


class SkillError(Exception):
    def __init__(self, code: int, message: str, retry_after: str | None = None) -> None:
        super().__init__(message)
        self.code, self.retry_after = code, retry_after


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise SkillError(2, message)


def fold(text: str) -> str:
    """Lower case without macrons, for matching names."""
    plain = unicodedata.normalize("NFKD", text)
    return " ".join("".join(c for c in plain if not unicodedata.combining(c)).casefold().replace("’", "'").split())


def fetch(url: str, hosts: Iterable[str], *, timeout: int = 60) -> bytes:
    try:
        return nzfetch.fetch_bytes(url, timeout=timeout, allowed_hosts=hosts, expect_json=False)[0]
    except nzfetch.RateLimited as exc:
        raise SkillError(4, f"network error: rate limited: {exc}", exc.retry_after) from exc
    except nzfetch.Blocked as exc:
        raise SkillError(4, f"network error: {exc}") from exc
    except nzfetch.FetchError as exc:
        raise SkillError(5, f"{exc} ({url})") from exc


def decode(body: bytes, name: str) -> str:
    try:
        text = body.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise SkillError(6, f"schema failure: {name} is not UTF-8 text") from exc
    if text.lstrip()[:1] == "<":
        raise SkillError(6, f"schema failure: {name} is a web page, not data")
    return text


def read_csv(text: str, name: str, columns: Iterable[str]) -> list[dict[str, str]]:
    """Rows of a CSV that must have these columns and at least one row."""
    try:
        reader = csv.DictReader(io.StringIO(text), strict=True)
        missing = [column for column in columns if column not in (reader.fieldnames or [])]
        if missing:
            raise SkillError(6, f"schema failure: {name} no longer has column(s): {', '.join(missing)}")
        rows = list(reader)
    except csv.Error as exc:
        raise SkillError(6, f"schema failure: {name} is not a readable CSV: {exc}") from exc
    if not rows:
        raise SkillError(6, f"schema failure: {name} has no rows")
    if any(None in row or None in row.values() for row in rows):
        raise SkillError(6, f"schema failure: {name} has a broken row, so part of it may be missing")
    return rows


def number(raw: Any, what: str) -> float:
    try:
        value = float(str(raw).strip())
    except ValueError as exc:
        raise SkillError(6, f"schema failure: {what} is not a number: {raw!r}") from exc
    if not math.isfinite(value):
        raise SkillError(6, f"schema failure: {what} is not a finite number")
    return value


def iso_date(raw: Any, what: str) -> str:
    try:
        return date.fromisoformat(str(raw).strip()).isoformat()
    except ValueError as exc:
        raise SkillError(6, f"schema failure: {what} is not a date: {raw!r}") from exc


def day(raw: str) -> str:
    """argparse type for YYYY-MM-DD."""
    try:
        return date.fromisoformat(raw).isoformat()
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"expected a date as YYYY-MM-DD, got {raw!r}") from exc


def positive(raw: str) -> int:
    if not raw.isdigit() or int(raw) == 0:
        raise argparse.ArgumentTypeError(f"expected a whole number above 0, got {raw!r}")
    return int(raw)


def one_of(query: str, names: Iterable[str], label: str) -> str:
    """The single name matching the query: exact, then by words contained."""
    names = sorted(set(names))
    wanted = fold(query)
    for test in (lambda n: fold(n) == wanted, lambda n: bool(wanted) and wanted in fold(n)):
        hits = [name for name in names if test(name)]
        if len(hits) == 1:
            return hits[0]
        if hits:
            raise SkillError(2, f"{query!r} matches more than one {label}: {'; '.join(hits)}")
    raise SkillError(2, f"no {label} matches {query!r}. Choose from: {'; '.join(names)}")


def page(rows: list[Any], limit: int | None) -> tuple[list[Any], dict[str, Any]]:
    shown = rows[:limit] if limit else rows
    return shown, {"total": len(rows), "returned": len(shown), "complete": len(shown) == len(rows)}


def run(
    name: str,
    parser: argparse.ArgumentParser,
    argv: list[str] | None,
    source_url: str,
    publisher: str,
    licence: str,
) -> int:
    """Each command returns (rows, meta, columns). Print them as JSON or a plain table."""
    argv = sys.argv[1:] if argv is None else argv
    as_json = "--json" in argv
    try:
        args = parser.parse_args(argv)
        command: Callable[..., tuple[list[dict[str, Any]], dict[str, Any], tuple[str, ...]]] = args.func
        rows, extra, columns = command(args)
        meta: dict[str, Any] = provenance(
            extra.pop("source_url", source_url),
            extra.pop("publisher", publisher),
            licence=extra.pop("licence", licence),
            latest_data=extra.pop("latest_data", None),
        )
        meta.update(extra)
        text = json.dumps(result_envelope(rows, meta), indent=2, ensure_ascii=False, allow_nan=False)
    except SkillError as exc:
        if as_json:
            meta = provenance(source_url, publisher, licence=licence)
            print(json.dumps(error_envelope(exc.code, str(exc), meta, retry_after=exc.retry_after), indent=2, ensure_ascii=False))
        else:
            print(f"{name}: {exc}", file=sys.stderr)
        return exc.code
    if as_json:
        print(text)
        return 0
    print(" | ".join(columns))
    for row in rows:
        print(" | ".join("-" if row.get(column) is None else str(row[column]) for column in columns))
    if meta.get("returned", 0) < meta.get("total", 0):
        print(f"Showing {meta['returned']} of {meta['total']} rows; raise --limit for the rest.")
    for key, value in meta.items():
        if key not in {"total", "returned", "complete", "source_url", "publisher", "retrieved_at", "licence"} and value:
            print(f"{key.replace('_', ' ')}: {value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)}")
    print(f"Source: {meta['publisher']}, {meta['source_url']} (retrieved {meta['retrieved_at']}). {meta['licence']}")
    return 0
