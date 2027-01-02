#!/usr/bin/env python3
"""Fetch, match and print helpers for this skill (standard library only)."""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import math
import os
import pathlib
import re
import signal
import sys
import time
import unicodedata
import urllib.parse
from datetime import date, datetime, timezone
from typing import Any, Callable, Iterable

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "lib"))
import cli_args  # noqa: E402
import nzfetch  # noqa: E402
import nztime  # noqa: E402

HOSTS = ("www.comcom.govt.nz",)
PUBLISHER = "Commerce Commission"
LICENCE = "CC BY 4.0, third-party material excepted (https://www.comcom.govt.nz/using-our-website/copyright/)"
CACHE_SECONDS = 24 * 3600


class SkillError(Exception):
    """A failure with the exit code from docs/contracts.md."""

    def __init__(self, code: int, message: str, retry_after: str | None = None) -> None:
        super().__init__(message)
        self.code, self.retry_after = code, retry_after


class ArgumentParser(argparse.ArgumentParser):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        kwargs.setdefault("allow_abbrev", False)
        super().__init__(*args, **kwargs)

    def error(self, message: str) -> None:
        raise SkillError(2, message)


def changed(message: str) -> SkillError:
    """The source no longer looks the way this skill reads it."""
    return SkillError(6, f"schema failure: {message}")


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def today() -> date:
    return nztime.now().date()


# ---- fetching


def fetch(url: str, *, timeout: int = 60, headers: dict[str, str] | None = None) -> bytes:
    try:
        return nzfetch.fetch_bytes(url, timeout=timeout, headers=headers, allowed_hosts=HOSTS, expect_json=False, same_page=True)[0]
    except nzfetch.RateLimited as exc:
        raise SkillError(4, f"network error: rate limited: {exc}", exc.retry_after) from exc
    except nzfetch.Blocked as exc:
        raise SkillError(4, f"network error: {exc}", exc.retry_after) from exc
    except nzfetch.WrongPage as exc:
        raise changed(f"the source sent another page: {exc}") from exc
    except nzfetch.UnexpectedReply as exc:
        raise changed(f"the source refused the request, so the address has probably moved: {exc}") from exc
    except nzfetch.FetchError as exc:
        raise SkillError(5, f"network error: {exc} ({url})", exc.retry_after) from exc


def fetch_page(url: str, must_contain: str) -> str:
    """A web page that proves it is the right one by containing a known phrase."""
    text = fetch(url).decode("utf-8", "replace")
    if must_contain not in text:
        raise changed(f"{url} no longer contains {must_contain!r}")
    return text


def cache_folder(skill: str) -> pathlib.Path:
    root = os.environ.get("XDG_CACHE_HOME") or pathlib.Path.home() / ".cache"
    return pathlib.Path(root) / "thecolab-skills" / skill


def fetch_file(url: str, skill: str, get: Callable[[str], bytes] | None = None) -> tuple[bytes, str]:
    """(body, time it was retrieved). File names carry their version, so a copy is kept for a day."""
    folder = cache_folder(skill)
    stem = hashlib.sha256(url.encode()).hexdigest()[:24]
    body_path, note_path = folder / f"{stem}.bin", folder / f"{stem}.json"
    try:
        note = json.loads(note_path.read_text(encoding="utf-8"))
        body = body_path.read_bytes()
        if 0 <= time.time() - note["saved"] < CACHE_SECONDS and note["url"] == url and hashlib.sha256(body).hexdigest() == note["sha256"]:
            return body, note["retrieved_at"]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    body, retrieved = (get or (lambda address: fetch(address, timeout=120)))(url), utc_now()
    try:
        folder.mkdir(parents=True, exist_ok=True)
        for old in folder.glob("*.*"):
            if old.suffix in (".bin", ".json") and time.time() - old.stat().st_mtime > CACHE_SECONDS:
                old.unlink()
        for path, data in ((body_path, body), (note_path, json.dumps({
                "url": url, "saved": time.time(), "retrieved_at": retrieved, "sha256": hashlib.sha256(body).hexdigest()}).encode())):
            part = path.with_name(f"{path.name}.{os.getpid()}.part")
            part.write_bytes(data)
            os.replace(part, path)
    except OSError:
        pass  # The copy only saves a download.
    return body, retrieved


def links(page_html: str, page_url: str, pattern: str) -> list[str]:
    """Absolute addresses of the links on a page whose href matches, in page order and without repeats."""
    found = (html.unescape(href) for href in re.findall(r"""href=["']([^"']+)["']""", page_html))
    return list(dict.fromkeys(urllib.parse.urljoin(page_url, href) for href in found if re.search(pattern, href)))


def plain(fragment: str) -> str:
    """The text of a piece of HTML on one line."""
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragment)).split())


# ---- values


def number(raw: Any) -> float | None:
    """A finite number, or None when the source has none (blank, NA, text)."""
    try:
        value = float(str(raw).strip())
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def tidy(value: float | None) -> float | int | None:
    """Drop the noise of binary fractions without rounding away what was published."""
    if value is None:
        return None
    value = float(f"{value:.10g}")
    return int(value) if value.is_integer() and abs(value) < 1e15 else value


def fold(text: str) -> str:
    """Lower case without macrons or punctuation, for matching names."""
    text = re.sub("['\u2018\u2019\u02bb]", "", text.replace("&", " and "))
    stripped = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c)).casefold()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", stripped).split())


def day(raw: str) -> date:
    """argparse type for YYYY-MM-DD."""
    try:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
            raise ValueError
        return date.fromisoformat(raw)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"expected a date as YYYY-MM-DD, got {raw!r}") from exc


def positive(raw: str) -> int:
    if not raw.isascii() or not raw.isdigit() or int(raw) == 0:
        raise argparse.ArgumentTypeError(f"expected a whole number above 0, got {raw!r}")
    return int(raw)


def month(raw: str) -> str:
    """argparse type for YYYY-MM."""
    if not re.fullmatch(r"(19|20)\d\d-(0[1-9]|1[0-2])", raw):
        raise argparse.ArgumentTypeError(f"expected a month as YYYY-MM, got {raw!r}")
    return raw


def year(raw: str) -> int:
    if not re.fullmatch(r"(19|20)\d\d", raw):
        raise argparse.ArgumentTypeError(f"expected a year such as 2025, got {raw!r}")
    return int(raw)


# ---- choosing names


def choices(names: Iterable[str], most: int = 40) -> str:
    names = sorted(set(names), key=fold)
    more = f"; and {len(names) - most} more" if len(names) > most else ""
    return "; ".join(names[:most]) + more


def matching(query: str, names: Iterable[str], *, every: bool = False) -> list[str]:
    """Names equal to the query, or else those with all of its words in a row. `every` gives both kinds together."""
    names, wanted = sorted(set(names)), fold(query)
    exact = [name for name in names if fold(name) == wanted and not every]
    return exact or [name for name in names if wanted and f" {wanted}" in f" {fold(name)}"]


def one_of(query: str, names: Iterable[str], label: str) -> str:
    names = sorted(set(names))
    hits = matching(query, names)
    if len(hits) == 1:
        return hits[0]
    if hits:
        raise SkillError(2, f"{query!r} matches more than one {label}: {choices(hits)}")
    raise SkillError(2, f"no {label} matches {query!r}. Choose from: {choices(names)}")


def some_of(query: str, names: Iterable[str], label: str, *, every: bool = False) -> list[str]:
    """Every name that matches. Nothing matching is an error, because the name is unknown."""
    names = sorted(set(names))
    hits = matching(query, names, every=every)
    if not hits:
        raise SkillError(2, f"no {label} matches {query!r}. Choose from: {choices(names)}")
    return hits


# ---- answers


def page(rows: list[Any], limit: int | None) -> tuple[list[Any], dict[str, Any]]:
    shown = rows[:limit] if limit else rows
    return shown, {"total": len(rows), "returned": len(shown), "complete": len(shown) == len(rows)}


def finish(meta: dict[str, Any], warnings: Iterable[str] = (), skipped: list[str] | None = None) -> dict[str, Any]:
    """Add warnings, and count and name records that could not be read. Those make the answer partial."""
    said = [text for text in warnings if text]
    if skipped:
        meta["skipped_records"] = len(skipped)
        meta["complete"] = False
        said.append(f"PARTIAL: {len(skipped)} record(s) could not be read and are left out: {'; '.join(skipped[:5])}{' ...' if len(skipped) > 5 else ''}")
    if said:
        meta["warnings"] = said
    return meta


def show(value: Any) -> str:
    if value is None:
        return "-"
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


Answer = tuple[list[dict[str, Any]], dict[str, Any], tuple[str, ...]]


def run(name: str, parser: argparse.ArgumentParser, argv: list[str] | None, source_url: str) -> int:
    """Each command returns (rows, meta, columns). Print them as JSON or as a plain table."""
    if argv is None:
        argv = sys.argv[1:]
        if hasattr(signal, "SIGPIPE"):  # end quietly when the reader, such as head, stops early
            signal.signal(signal.SIGPIPE, signal.SIG_DFL)
    as_json = "--json" in argv
    try:
        try:
            args = cli_args.parse(parser, argv)
            command: Callable[..., Answer] = args.func
            rows, extra, columns = command(args)
        except (KeyError, IndexError, ValueError, TypeError, AttributeError) as exc:
            raise changed(f"the source could not be read ({type(exc).__name__}: {exc})") from exc
        meta: dict[str, Any] = dict(provenance(
            extra.pop("source_url", source_url),
            PUBLISHER,
            licence=LICENCE,
            latest_data=extra.pop("latest_data", None),
            retrieved_at=extra.pop("retrieved_at", None),
        ))
        meta.update(extra)
        text = json.dumps(result_envelope(rows, meta), indent=2, ensure_ascii=False, allow_nan=False)
    except SkillError as exc:
        if as_json:
            meta = provenance(source_url, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(exc.code, str(exc), meta, retry_after=exc.retry_after), indent=2, ensure_ascii=False))
        else:
            print(f"{name}: {exc}", file=sys.stderr)
        return exc.code
    if as_json:
        print(text)
        return 0
    if rows:
        print(" | ".join(columns))
        for row in rows:
            print(" | ".join(show(row.get(column)) for column in columns))
    else:
        print("No matching records.")
    if meta.get("returned", 0) < meta.get("total", 0):
        print(f"Showing {meta['returned']} of {meta['total']}; raise --limit for the rest.")
    for key, value in meta.items():
        if key in {"total", "returned", "complete", "source_url", "publisher", "retrieved_at", "licence"} or value in (None, [], {}):
            continue
        for line in value if key == "warnings" else [value]:
            print(f"{key.replace('_', ' ').rstrip('s') if key == 'warnings' else key.replace('_', ' ')}: {show(line)}")
    print(f"source: {meta['publisher']}, {meta['source_url']} (retrieved {meta['retrieved_at']}). {meta['licence']}")
    return 0
