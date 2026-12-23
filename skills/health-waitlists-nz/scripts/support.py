#!/usr/bin/env python3
"""Fetching, provenance envelope, name matching and output shared by this skill's commands."""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from collections.abc import Callable, Iterable
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ERROR_TYPES = {
    2: "invalid_input",
    4: "blocked",
    5: "upstream_unavailable",
    6: "schema_failure",
    7: "unsupported_operation",
}
TIMEOUT_SECONDS = 30


class SkillError(Exception):
    """A failure with a repository exit code."""

    def __init__(self, code: int, message: str, retry_after: str | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.retry_after = retry_after


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise SkillError(2, message)


def fetch(url: str, host: str, *, max_bytes: int | None = None) -> bytes:
    """One GET, pinned to one host, with every failure typed."""
    try:
        return nzfetch.fetch_bytes(url, timeout=TIMEOUT_SECONDS, allowed_hosts={host}, max_bytes=max_bytes)[0]
    except nzfetch.RateLimited as exc:
        raise SkillError(4, f"network error: rate limited: {exc}", exc.retry_after) from exc
    except nzfetch.Blocked as exc:
        raise SkillError(4, f"network error: blocked: {exc}") from exc
    except nzfetch.FetchError as exc:
        raise SkillError(5, f"network error: {exc}") from exc


def fold(text: object) -> str:
    """Case-, macron- and spacing-insensitive form of a label."""
    plain = unicodedata.normalize("NFKD", str(text))
    plain = "".join(char for char in plain if not unicodedata.combining(char))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", plain.lower()).split())


def match_name(wanted: str, names: Iterable[str], what: str, aliases: dict[str, str] | None = None) -> str:
    """Resolve a user's name to exactly one source label, or fail and list the choices."""
    choices = sorted(set(names))
    key = fold(wanted)
    if not key:
        raise SkillError(2, f"{what} must not be empty")
    key = fold((aliases or {}).get(key, key))
    exact = [name for name in choices if fold(name) == key]
    if len(exact) == 1:
        return exact[0]
    partial = [name for name in choices if f" {key}" in f" {fold(name)}"]
    if len(partial) == 1:
        return partial[0]
    if partial:
        raise SkillError(2, f"{what} {wanted!r} matches more than one: {'; '.join(partial)}")
    raise SkillError(2, f"unknown {what} {wanted!r}. Choose from: {'; '.join(choices)}")


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def stale_warning(latest: date, max_age_days: int, today: date, what: str) -> str | None:
    age = (today - latest).days
    if age <= max_age_days:
        return None
    return f"STALE: {what} is {latest.isoformat()}, {age} days old; a newer release was expected. Do not present it as current."


def limit_rows(rows: list[dict[str, Any]], limit: int, meta: dict[str, Any]) -> list[dict[str, Any]]:
    """Cut to --limit and say so, so a short list is never mistaken for the whole."""
    shown = rows[:limit]
    meta["rows_matched"] = len(rows)
    meta["rows_returned"] = len(shown)
    meta["truncated"] = len(shown) < len(rows)
    if meta["truncated"]:
        meta.setdefault("warnings", []).append(f"PARTIAL: showing {len(shown)} of {len(rows)} rows; raise --limit to see the rest.")
    return shown


def positive_int(value: str) -> int:
    if not re.fullmatch(r"[1-9][0-9]{0,4}", value):
        raise argparse.ArgumentTypeError("must be a whole number from 1 to 99999")
    return int(value)


def _show(value: object) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, int):
        return f"{value:,}"
    if isinstance(value, float):
        return f"{value:,.2f}".rstrip("0").rstrip(".")
    if isinstance(value, dict):
        return "; ".join(f"{key} ({', '.join(items)})" for key, items in value.items())
    if isinstance(value, list):
        return "; ".join(_show(item) for item in value)
    return str(value)


def print_human(meta: dict[str, Any], results: list[dict[str, Any]]) -> None:
    for row in results:
        print(" | ".join(f"{key.replace('_', ' ')}: {value if key.endswith('year') else _show(value)}" for key, value in row.items() if value is not None or key in ("value", "status")))
    if not results:
        print("No rows.")
    print()
    for key, value in meta.items():
        if key != "warnings":
            print(f"{key.replace('_', ' ')}: {_show(value)}")
    for warning in meta.get("warnings", []):
        print(f"! {warning}")


def run(
    argv: list[str] | None,
    build_parser: Callable[[], argparse.ArgumentParser],
    base_meta: dict[str, Any],
) -> int:
    """Parse, dispatch to args.func(args, meta) -> rows, and print one envelope."""
    argv = sys.argv[1:] if argv is None else argv
    meta: dict[str, Any] = {**base_meta, "retrieved_at": now_utc()}
    try:
        args = build_parser().parse_args(argv)
        results = args.func(args, meta)
    except SkillError as exc:
        if "--json" in argv:
            error: dict[str, Any] = {"code": exc.code, "type": ERROR_TYPES[exc.code], "message": str(exc)}
            if exc.retry_after is not None:
                error["retry_after"] = exc.retry_after
            print(json.dumps({"meta": meta, "results": [], "error": error}, indent=2, ensure_ascii=False))
        else:
            print(f"error: {exc}", file=sys.stderr)
        return exc.code
    if args.json:
        print(json.dumps({"meta": meta, "results": results}, indent=2, ensure_ascii=False))
    else:
        print_human(meta, results)
    return 0
