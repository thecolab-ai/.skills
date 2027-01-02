"""Plumbing shared by this skill's commands: fetching, errors, page reading and output (stdlib only)."""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
import unicodedata
import urllib.parse
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Callable

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402
import nztime  # noqa: E402
from provenance import error_envelope, provenance  # noqa: E402

MONTHS = ("january february march april may june july august september october november december").split()
TIMEOUT = 15


class SkillError(Exception):
    """A failure with its exit code: 2 input, 4 blocked, 5 unavailable, 6 changed source, 7 unsupported."""

    def __init__(self, code: int, message: str, retry_after: str | None = None):
        super().__init__(message)
        self.code, self.retry_after = code, retry_after


class ArgumentParser(argparse.ArgumentParser):
    def __init__(self, *args: Any, **kwargs: Any):
        kwargs.setdefault("allow_abbrev", False)
        super().__init__(*args, **kwargs)

    def error(self, message: str) -> None:
        raise SkillError(2, message)


class Answer:
    """What a command found. ``partial`` marks an answer with records left out."""

    def __init__(self, results: list[dict[str, Any]], *, source_url: str, latest_data: str | None = None,
                 warnings: list[str] | None = None, skipped: int = 0, partial: bool = False,
                 empty: str = "Nothing matched.", **extra: Any):
        self.results, self.source_url, self.latest_data = results, source_url, latest_data
        self.warnings, self.skipped, self.extra = warnings or [], skipped, extra
        self.partial = partial or bool(skipped)
        self.empty = empty


# -- text ----------------------------------------------------------------------------------


def clean(text: Any) -> str:
    """Source text with entities read and every run of spaces made one."""
    text = html.unescape(str(text or "")).replace("\xa0", " ")
    return " ".join(re.sub("[\u200b\u200c\u200d\u2060\ufeff\u00ad]", "", text).split())


def plain(text: Any) -> str:
    """For comparing only: case, macrons, punctuation and spacing do not matter."""
    text = unicodedata.normalize("NFKD", clean(text).casefold())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^\w]+", " ", re.sub("['\u2018\u2019\u02bb\u02bc`]", "", text)).replace("_", " ").split())


def month_number(name: str) -> int | None:
    key = plain(name)
    return next((i for i, month in enumerate(MONTHS, 1) if key == month or key == month[:3] or (key == "sept" and i == 9)), None)


def long_date(text: str) -> date | None:
    """The first '10 December 2026' in *text*."""
    found = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]{3,9})\.?,?\s+(20\d\d)\b", clean(text))
    month = month_number(found[2]) if found else None
    try:
        return date(int(found[3]), month, int(found[1])) if found and month else None
    except ValueError:
        return None


def today() -> date:
    """Today in New Zealand."""
    return nztime.now().date()


def pick(value: str, choices: list[str], what: str) -> str:
    """The one choice that *value* names, or an input error listing what there is."""
    exact = [c for c in choices if plain(c) == plain(value)]
    near = exact or [c for c in choices if plain(value) in plain(c)]
    if len(near) == 1:
        return near[0]
    if near:
        raise SkillError(2, f"{what} {value!r} matches more than one: {'; '.join(near[:12])}")
    raise SkillError(2, f"Unknown {what} {value!r}. The source lists: {'; '.join(choices[:60])}")


# -- fetching ------------------------------------------------------------------------------

LAST_FETCH: list[str] = []


def _stamp() -> None:
    LAST_FETCH[:] = [datetime.now(timezone.utc).isoformat(timespec="seconds")]


def fetch(url: str, hosts: tuple[str, ...], *, missing: str | None = None, same_page: bool = True,
          max_bytes: int = 32_000_000, timeout: int = TIMEOUT, as_json: bool = False) -> bytes:
    """The body of *url*. ``missing`` is the input error to give when the source answers 404."""
    try:
        body, _type, _final = nzfetch.fetch_bytes(url, timeout=timeout, allowed_hosts=hosts, same_page=same_page,
                                                  max_bytes=max_bytes, expect_json=as_json)
    except nzfetch.Blocked as exc:
        raise SkillError(4, f"network error: {exc}", exc.retry_after) from exc
    except nzfetch.FetchError as exc:
        if missing and exc.status == 404 and not exc.limited:
            raise SkillError(2, missing) from exc
        raise SkillError(5, f"network error: {exc}", exc.retry_after) from exc
    except nzfetch.WrongPage as exc:
        raise SkillError(6, f"{url} led somewhere else: {exc}") from exc
    if b"/TSPD/" in body and b"Please enable JavaScript to view the page content" in body:
        raise SkillError(4, "network error: blocked by MSD's JavaScript challenge")
    _stamp()
    return body


def fetch_page(url: str, hosts: tuple[str, ...], **options: Any) -> empty_page.Page:
    """A whole HTML page as a tree. A page that was cut short is refused."""
    markup = fetch(url, hosts, **options).decode("utf-8", "replace")
    return read_page(markup, url)


def read_page(markup: str, url: str) -> empty_page.Page:
    page = empty_page.read(markup)
    if not page.ended:
        raise SkillError(6, f"{url} is incomplete or no longer an HTML page")
    return page


def words(node: Any) -> str:
    """All text under a node on one line. A line break or a new block separates words, inline tags do not."""
    found: list[str] = []
    stack: list[Any] = [node]
    while stack:
        item = stack.pop()
        if isinstance(item, str):
            found.append(item)
        elif item.tag not in ("script", "style", "noscript", "template"):
            if item.tag in ("br", "p", "div", "li", "td", "th", "tr", "h1", "h2", "h3", "h4", "h5", "h6"):
                found.append(" ")
                stack.append(" ")
            stack.extend(reversed(item.children))
    return clean("".join(found))


def grid(table: Any) -> list[list[str]]:
    """A table as rows of cell text, header cells included, with spans repeated so columns line up."""
    rows: list[list[str]] = []
    carried: dict[int, tuple[int, str]] = {}
    for row in (n for n in table.walk() if n.tag == "tr"):
        cells: list[str] = []

        def fill() -> None:
            while len(cells) in carried:
                column = len(cells)
                left, text = carried[column]
                cells.append(text)
                if left > 1:
                    carried[column] = (left - 1, text)
                else:
                    del carried[column]

        for cell in (n for n in row.children if not isinstance(n, str) and n.tag in ("td", "th")):
            fill()
            span = [int(cell.get(a)) if cell.get(a).isdigit() else 1 for a in ("colspan", "rowspan")]
            for _ in range(min(max(span[0], 1), 50)):
                if span[1] > 1:
                    carried[len(cells)] = (span[1] - 1, words(cell))
                cells.append(words(cell))
        fill()
        rows.append(cells)
    return rows


def absolute(base: str, href: str) -> str:
    return urllib.parse.urljoin(base, href.strip())


# -- output --------------------------------------------------------------------------------


def _text(value: Any) -> str:
    if value is None:
        return "not published"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, dict):
        return ", ".join(f"{k.replace('_', ' ')} {_text(v)}" for k, v in value.items())
    if isinstance(value, list):
        return "; ".join(_text(v) for v in value) or "none"
    return f"{value:,}" if isinstance(value, int) and abs(value) >= 10_000 else str(value)


def as_lines(row: dict[str, Any]) -> str:
    """One record as text: its first field, then the rest as 'name: value', on one line when short."""
    fields = [(k, v) for k, v in row.items() if v is not None or k.endswith(("kg", "value", "count", "amount"))]
    head, rest = fields[0], fields[1:]
    parts = [_text(head[1]), *(f"{k.replace('_', ' ')}: {_text(v)}" for k, v in rest)]
    return " | ".join(parts) if sum(map(len, parts)) < 330 else "\n  ".join(parts)


def run(argv: list[str] | None, build: Callable[[], ArgumentParser], *, skill: str, source_url: str, publisher: str,
        licence: str, show: Callable[[dict[str, Any]], str] = as_lines) -> int:
    """Parse, call the command's ``run`` and print its Answer or error. Returns the exit code."""
    argv = sys.argv[1:] if argv is None else argv
    as_json = "--json" in argv
    LAST_FETCH.clear()

    def meta(url: str, latest: str | None = None) -> dict[str, Any]:
        found: dict[str, Any] = provenance(url, publisher, licence=licence, latest_data=latest,
                                           retrieved_at=LAST_FETCH[0] if LAST_FETCH else None)
        found["timezone"] = "Pacific/Auckland"
        return found

    try:
        args = build().parse_args(argv)
        if any(not word.strip() or re.fullmatch(r"--[a-z-]+=\s*", word) for word in argv):
            raise SkillError(2, "An argument was given an empty value: give a value or leave it out")
        answer = args.run(args)
        about = {**meta(answer.source_url, answer.latest_data), **answer.extra, "returned": len(answer.results)}
        if answer.partial:
            about.update(partial=True, skipped=answer.skipped)
        if not answer.results:
            about["note"] = answer.empty
        payload: dict[str, Any] = {"meta": about, "results": answer.results}
        if answer.warnings:
            about["warnings"] = answer.warnings
        code = 0
    except SkillError as exc:
        code = exc.code
        payload = error_envelope(code, str(exc), meta(source_url), retry_after=exc.retry_after)
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return code
    if code:
        print(f"{skill}: {payload['error']['message']}", file=sys.stderr)
        return code
    if payload["meta"].get("partial"):
        print(f"PARTIAL ANSWER: {payload['meta']['skipped']} records could not be read.")
    for warning in about.get("warnings", []):
        print(f"Warning: {warning}")
    if not payload["results"]:
        print(payload["meta"]["note"])
    for row in payload["results"]:
        print(show(row))
    note = f", data to {payload['meta']['latest_data']}" if payload["meta"].get("latest_data") else ""
    print(f"Source: {publisher}, {payload['meta']['source_url']}{note}, retrieved {payload['meta']['retrieved_at']}")
    return 0
