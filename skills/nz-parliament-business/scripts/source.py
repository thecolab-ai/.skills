#!/usr/bin/env python3
"""Fetching, errors and output shared by this skill's commands."""
from __future__ import annotations

import argparse
from datetime import datetime
import html
import json
import os
from pathlib import Path
import re
import sys
import unicodedata
import urllib.parse
import xml.etree.ElementTree as ET
import zipfile
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402
import nztime  # noqa: E402
from provenance import error_envelope, provenance, result_envelope  # noqa: E402

BROKEN = (ValueError, KeyError, IndexError, TypeError, AttributeError, ET.ParseError, zipfile.BadZipFile,
          zlib.error, EOFError, NotImplementedError)


class Invalid(Exception):
    """The request itself is wrong: exit 2."""


class Parser(argparse.ArgumentParser):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, allow_abbrev=False, **kwargs)

    def error(self, message):
        raise Invalid(message)


def clean(value) -> str:
    """Published text on one line, with invisible characters removed."""
    text = re.sub("[\u200b\u200c\u200d\u2060\ufeff\u00ad]", "", html.unescape(str(value or "")))
    return " ".join(text.split())


def plain(value) -> str:
    """Text for comparing only: case, macrons, quotes and dashes no longer matter."""
    text = re.sub("[\"'`\u2018-\u201f\u02bb\u02bc]", "", html.unescape(str(value or "")))
    text = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^\w&+]+", " ", text).casefold().split())


def has(term: str, *values) -> bool:
    """Every word of *term* starts a word in the values."""
    words = plain(" ".join(clean(v) for v in values)).split()
    return all(any(word.startswith(part) for word in words) for part in plain(term).split())


def day(text: str) -> str | None:
    """A date written like 26 November 2026 as 2026-11-26."""
    found = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]{3,9})\.?,?\s+(\d{4})\b", clean(text))
    if not found:
        return None
    for shape in ("%d %B %Y", "%d %b %Y"):
        try:
            return datetime.strptime(" ".join(found.groups()), shape).date().isoformat()
        except ValueError:
            continue
    return None


def today() -> str:
    """Today's date in New Zealand."""
    return datetime.now(nztime.NZ).date().isoformat()


def words(node) -> str:
    """All text under an element."""
    parts, stack = [], [node]
    while stack:
        item = stack.pop()
        if isinstance(item, str):
            parts.append(item)
        elif item.tag not in ("script", "style", "template", "svg"):
            if item.tag in ("br", "p", "li", "div", "td", "th", "h1", "h2", "h3", "h4", "tr"):
                parts.append(" ")
            stack.extend(reversed(item.children))
    return clean("".join(parts))


def within(node, tag: str, cls: str | None = None) -> list:
    """Elements below *node* with this tag, and this class when given."""
    return [n for n in node.walk() if n is not node and n.tag == tag and (cls is None or cls in n.classes())]


class Source:
    """One publisher. Remembers the last address asked for, so that errors can name it."""

    def __init__(self, url: str, owner: str, hosts: set[str], licence: str):
        self.start, self.owner, self.hosts, self.licence = url, owner, hosts, licence
        self.url = url

    def get(self, url: str, *, max_bytes: int = 5_000_000) -> bytes:
        self.url = url
        body, _, _ = nzfetch.fetch_bytes(url, allowed_hosts=self.hosts, timeout=20, max_bytes=max_bytes,
                                         same_page=True, expect_json=False)
        return body

    def page(self, url: str):
        """A complete HTML page as a tree."""
        return self.tree(self.get(url))

    @staticmethod
    def tree(body: bytes):
        text = body.decode("utf-8")
        if not text.rstrip()[-300:].lower().count("</html>"):
            raise ValueError("incomplete page")
        return empty_page.read(text)

    def run(self, argv: list[str], parser: Parser) -> dict:
        self.url, retry = self.start, None
        try:
            args = parser.parse_args(argv)
            results, info = args.call(args)
            meta = provenance(info.pop("source_url", self.start), self.owner, licence=self.licence,
                              latest_data=info.pop("latest_data", None))
            now = datetime.fromisoformat(meta["retrieved_at"].replace("Z", "+00:00"))
            meta["retrieved_at_nz"] = now.astimezone(nztime.NZ).isoformat()
            skipped = info.pop("skipped", [])
            meta.update(returned=len(results), partial=bool(skipped), skipped_count=len(skipped), **info)
            if skipped:
                meta["skipped"] = skipped
            return result_envelope(results, meta)
        except Invalid as exc:
            code, message = 2, str(exc)
        except nzfetch.FetchError as exc:
            changed = isinstance(exc, nzfetch.UnexpectedReply)
            code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if changed else 5
            message, retry = f"network error: {exc}" if code < 6 else str(exc), exc.retry_after
        except BROKEN as exc:
            code, message = 6, f"The source has changed or cannot be verified: {exc}"
        return error_envelope(code, message, provenance(self.url, self.owner), retry_after=retry)


def add_json(*parsers) -> None:
    for parser in parsers:
        parser.add_argument("--json", action="store_true", help="emit machine-readable JSON")


def emit(data: dict, as_json: bool, show) -> int:
    """Print the answer and return the exit code. *show* prints one record as text."""
    try:
        _write(data, as_json, show)
        sys.stdout.flush()
    except BrokenPipeError:  # the reader, such as head, stopped early
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    return data.get("error", {}).get("code", 0)


def _write(data: dict, as_json: bool, show) -> None:
    meta = data["meta"]
    if as_json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    elif "error" in data:
        print(data["error"]["message"], meta["source_url"], file=sys.stderr)
    else:
        for row in data["results"]:
            show(row)
        if not data["results"]:
            print("No matching records.")
        if meta["partial"]:
            print(f"PARTIAL: {meta['skipped_count']} records could not be read: " + "; ".join(meta["skipped"]))
        for key, value in meta.items():
            if key not in ("skipped", "skipped_count", "partial", "publisher") and value not in (None, []) and not isinstance(value, dict):
                print(f"{key}: " + ("; ".join(map(str, value)) if isinstance(value, list) else str(value)))
