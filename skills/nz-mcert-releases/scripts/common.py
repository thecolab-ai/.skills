#!/usr/bin/env python3
"""Page reading, dates, errors and output for this skill's commands (stdlib and repository lib/ only)."""
from __future__ import annotations

import argparse
import difflib
import html
import json
import os
import re
import sys
import unicodedata
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import urljoin

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import cli_args  # noqa: E402
import empty_page  # noqa: E402
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

Node = empty_page.Node
MONTHS = "january february march april may june july august september october november december".split()


class InputError(ValueError):
    """The question cannot be asked: exit 2."""


class SourceError(ValueError):
    """The source is not in the form this skill reads: exit 6."""


class Unsupported(ValueError):
    """The source has it, but not in a form this skill can read: exit 7."""


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


class Source:
    """Fetches from the declared hosts and remembers the address, so that an error can name it."""

    def __init__(self, url: str, hosts: tuple[str, ...]):
        self.url, self.hosts = url, frozenset(hosts)

    def text(self, url: str, *, encoding: str = "utf-8", max_bytes: int = 5_000_000) -> str:
        self.url = url
        return nzfetch.fetch_text(url, encoding=encoding, timeout=25, max_bytes=max_bytes,
                                  allowed_hosts=self.hosts, same_page=True)

    def data(self, url: str, *, max_bytes: int = 20_000_000) -> bytes:
        self.url = url
        body, _, _ = nzfetch.fetch_bytes(url, timeout=25, max_bytes=max_bytes, allowed_hosts=self.hosts,
                                         expect_json=False, same_page=True)
        return body

    def page(self, url: str) -> empty_page.Page:
        return read(self.text(url))


def read(markup: str) -> empty_page.Page:
    page = empty_page.read(markup)
    if not page.ended:
        raise SourceError("the page is cut off before its end")
    return page


def words(node: Node | str | None, skip: tuple[str, ...] = ()) -> str:
    """The text of an element on one line. Block elements and line breaks become spaces, inline ones do not."""
    out: list[str] = []

    def add(item) -> None:
        if isinstance(item, str):
            out.append(item)
        elif item.tag not in empty_page.UNSEEN and item.tag not in skip:
            gap = " " if item.tag in empty_page.BLOCK or item.tag == "br" else ""
            out.append(gap)
            for child in item.children:
                add(child)
            out.append(gap)

    if node is not None:
        add(node)
    text = re.sub("[\u200b-\u200f\u2060\ufeff\u00ad]", "", "".join(out))
    return " ".join(text.split())


def elements(node: Node) -> list[Node]:
    return [child for child in node.children if isinstance(child, Node)]


def inner(node: Node, *tags: str) -> list[Node]:
    return [item for item in node.walk() if item.tag in tags and item is not node]


def table_rows(table: Node) -> list[list[Node]]:
    """The cells of each row of this table, leaving out tables inside it."""
    rows = []
    for row in inner(table, "tr"):
        owner = next(up for up in row.up() if up.tag == "table")
        if owner is table:
            rows.append([cell for cell in elements(row) if cell.tag in ("td", "th")])
    return rows


def links(node: Node, base: str) -> list[dict]:
    """The labelled links in an element. Neighbouring pieces of one link are joined, unlabelled ones left out."""
    found: list[dict] = []
    for anchor in ([node] if node.tag == "a" else []) + inner(node, "a"):
        href, label = re.sub(r"^(?:\s|%20)+", "", anchor.get("href").strip()), words(anchor)
        if not href or href.startswith(("#", "mailto:", "tel:", "javascript:")) or not label:
            continue
        url = urljoin(base, href).replace(" ", "%20")
        if found and found[-1]["url"] == url:
            found[-1]["label"] = f"{found[-1]['label']} {label}"
        else:
            found.append({"label": label, "url": url})
    return found


def plain(text) -> str:
    """Text for comparing only: case, macrons, quotes, dashes and odd spaces do not matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-/_\u2010-\u2015\u2212]", " ", text).casefold().split())


def matches(query: str, *texts) -> bool:
    """Every word of the query starts a word in the texts, singular or plural. Short words must be the whole word."""
    text = " ".join(plain(part) for part in texts)

    def pattern(word: str) -> str:
        if len(word) < 4:
            return re.escape(word) + r"s?(?!\w)"
        if word.endswith(("y", "ies")):
            return re.escape(word[:-1] if word.endswith("y") else word[:-3]) + "(?:y|ie)"
        return re.escape(word[:-1] if word.endswith("s") and not word.endswith("ss") and len(word) > 4 else word)
    return all(re.search(r"(?<!\w)" + pattern(word), text) for word in plain(query).split())


def choose(wanted: str, known: list[str], what: str) -> str:
    """The one known name that was meant, or an error that lists them."""
    names = list(dict.fromkeys(known))
    exact = [name for name in names if plain(name).replace(" ", "") == plain(wanted).replace(" ", "")]
    near = exact or [name for name in names if matches(wanted, name)]
    if len(near) == 1:
        return near[0]
    problem = "is not listed" if not near else "matches more than one"
    raise InputError(f"{what} {wanted!r} {problem}. Choose from: {'; '.join(near or names)}")


def iso_day(text: str) -> date:
    try:
        if not re.fullmatch(r"\d{4}-\d\d-\d\d", text):
            raise ValueError
        return date.fromisoformat(text)
    except ValueError:
        raise InputError(f"{text!r} is not a date. Write it as YYYY-MM-DD") from None


def count(text: str) -> int:
    if not re.fullmatch(r"\d{1,5}", text) or int(text) < 1:
        raise InputError("--limit must be a whole number of 1 or more")
    return int(text)


def month_number(name: str) -> int | None:
    """1 to 12 for a month's name or short form, allowing a slip such as "Novermber"."""
    name = name.casefold()
    short = [number for number, full in enumerate(MONTHS, 1) if len(name) >= 3 and full.startswith(name)]
    near = difflib.get_close_matches(name, MONTHS, 1, 0.8)
    return short[0] if len(short) == 1 else 9 if name == "sept" else MONTHS.index(near[0]) + 1 if near else None


def written_day(text: str) -> date | None:
    """A date such as "14 December 2026" or "Friday, 4 Dec 2026", or None when it is not one."""
    found = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]{3,10})\.?,?\s+(\d{4})\b", text or "")
    if not found:
        return None
    month = month_number(found[2])
    try:
        return date(int(found[3]), month, int(found[1])) if month else None
    except ValueError:
        return None


def today() -> date:
    return datetime.now(NZ).date()


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def nz_clock(stamp: str) -> str:
    when = datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone(NZ)
    return when.strftime("%Y-%m-%d %H:%M %Z")


def run(parser: Parser, argv: list[str] | None, source: Source, publisher: str, licence: str, answer, show) -> int:
    """Ask, then print either the answer or one honest error. ``answer(args)`` returns (results, details)."""
    argv = sys.argv[1:] if argv is None else argv
    as_json = "--json" in argv

    def refuse(message: str) -> None:
        raise InputError(message)

    try:
        args = cli_args.parse(parser, argv, refuse)
        results, details = answer(args)
    except (ValueError, LookupError, AttributeError, nzfetch.FetchError) as exc:
        if isinstance(exc, InputError):
            code, message = 2, str(exc)
        elif isinstance(exc, Unsupported):
            code, message = 7, str(exc)
        elif isinstance(exc, nzfetch.Blocked):
            code, message = 4, f"network error: {exc}"
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code, message = 5, f"network error: {exc}"
        else:
            reason = str(exc) if isinstance(exc, ValueError) else f"unreadable layout ({type(exc).__name__}: {exc})"
            code, message = 6, f"The source has changed or is incomplete: {reason}"
        if code not in (2, 7):
            message += f" ({source.url})"
        if as_json:
            print(json.dumps(error_envelope(code, message, provenance(source.url, publisher),
                                            retry_after=getattr(exc, "retry_after", None)), ensure_ascii=False, indent=2))
        else:
            print(message, file=sys.stderr)
        return code
    details = dict(details)
    url = details.pop("source_url", source.url)
    meta = {**provenance(url, publisher, licence=licence, latest_data=details.pop("latest_data", None),
                         retrieved_at=details.pop("retrieved_at", None)), **details}
    try:
        if args.json:
            print(json.dumps(result_envelope(results, meta), ensure_ascii=False, indent=2))
        else:
            show(results, meta)
            show_source(meta, licence)
        sys.stdout.flush()
    except BrokenPipeError:  # the reader, such as "head", has seen enough
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
    return 0


def show_source(meta: dict, licence: str) -> None:
    print(f"\nSource: {meta['publisher']}, {meta['source_url']}")
    for more in meta.get("other_source_urls", []):
        print(f"        {more}")
    print(f"Retrieved {nz_clock(meta['retrieved_at'])}. Licence: {licence}")
    if meta.get("partial"):
        print("PARTIAL ANSWER: see the skipped entries.")
    for item in meta.get("skipped", []):
        print("  Skipped: " + ", ".join(f"{key} {value}" for key, value in item.items() if value))
