"""Describe a request that failed because every source behind it failed.

Sources can fail in different ways at once. The exit code, message and retry time
must not depend on which was asked first, and none of the failures may be dropped.
"""
from __future__ import annotations

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any

# A changed source needs a fix, so it outranks an outage that may clear by itself.
# "Blocked or rate-limited" outranks "down" because the caller has to back off.
CODE_ORDER = (6, 7, 4, 5)


def retry_seconds(value: str, now: datetime | None = None) -> float | None:
    """Seconds asked for by a Retry-After value: a number, or an HTTP date."""
    try:
        return float(int(value))
    except ValueError:
        pass
    try:
        when = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return (when - (now or datetime.now(timezone.utc))).total_seconds()


def describe(exc: Any) -> dict[str, Any]:
    """The code, message and any retry time of one failed source."""
    entry = {"code": exc.code, "error": str(exc)}
    if exc.retry_after is not None:
        entry["retry_after"] = exc.retry_after
    return entry


def with_wait(entry: dict[str, Any]) -> str:
    """One failed source for a text answer: its message and any retry time."""
    wait = entry.get("retry_after")
    text = f" (retry after: {wait})" if wait else ""
    return entry["error"] if text in entry["error"] else entry["error"] + text


def ranked(failures: list[tuple[str, Any]]) -> list[tuple[str, Any]]:
    """The failures in the order they are reported, whatever order the sources were asked in."""
    def rank(failure: tuple[str, Any]) -> tuple[int, str]:
        code = failure[1].code
        return (CODE_ORDER.index(code) if code in CODE_ORDER else len(CODE_ORDER), failure[0])

    return sorted(failures, key=rank)


def combine(failures: list[tuple[str, Any]]) -> tuple[int, str, str | None]:
    """Return one (code, message, retry_after) for sources that all failed.

    Each failure is (source name, exception with `code` and `retry_after`). The message
    names every source, starting with one that has the returned code. The retry time is
    the longest any source asked for.
    """
    ordered = ranked(failures)
    waits = [exc.retry_after for _, exc in ordered if exc.retry_after is not None]
    longest = max(waits, key=lambda value: (seconds if (seconds := retry_seconds(value)) is not None else -1.0), default=None)
    return ordered[0][1].code, "; ".join(f"{name}: {exc}" for name, exc in ordered), longest
