#!/usr/bin/env python3
"""Read WorkSafe New Zealand pages, and answer in one JSON or text shape (stdlib only)."""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import cli_args  # noqa: E402
import empty_page  # noqa: E402
import nzfetch  # noqa: E402
import nztime  # noqa: E402

HOST = "www.worksafe.govt.nz"
BASE = "https://" + HOST
PUBLISHER = "WorkSafe New Zealand"
LICENCE = ("WorkSafe copyright: free accurate reproduction with source and copyright acknowledged, third-party material "
           "excluded (https://www.worksafe.govt.nz/about-us/about-this-site/copyright/)")
EMPTY = "No results found. Try another filter or search term."
# The site's own logo has one stray closing tag on every page.
KNOWN_DAMAGE = ("</g> not opened in <svg#Layer_1>",)
PAGE_SIZE = 20
MAX_PAGES = 20
PAUSE = 0.6
SUPERSCRIPT = str.maketrans("0123456789-+", "⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺")
SKIP_TAGS = frozenset("script style svg template noscript head".split())


class InputError(ValueError):
    """The request cannot be answered as typed."""


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


# -- fetching ---------------------------------------------------------------------------------

def fetch(url: str, **options: Any) -> bytes:
    body, _, _ = nzfetch.fetch_bytes(url, timeout=20, allowed_hosts={HOST}, expect_json=False, same_page=True, **options)
    return body


def fetch_page(url: str) -> str:
    markup = fetch(url, accept="text/html").decode("utf-8")
    empty_page.loaded(markup)
    return markup


# -- reading markup ---------------------------------------------------------------------------

def tidy(value: str) -> str:
    """Join spaces, and drop the invisible characters that WorkSafe's editor leaves behind."""
    value = "".join(c for c in value.replace("\xa0", " ") if unicodedata.category(c) != "Cf")
    return " ".join(value.split())


def text(node: empty_page.Node) -> str:
    """Text of a node with one line per block, list item or line break. Superscripts stay raised."""
    parts: list[str] = []

    def walk(item: Any) -> None:
        if isinstance(item, str):
            parts.append(" ".join(re.split(r"\s+", item)))
        elif item.tag == "br":
            parts.append("\n")
        elif item.tag == "sup":
            inner = "".join(c for c in item.children if isinstance(c, str)).strip()
            parts.append(inner.translate(SUPERSCRIPT) if re.fullmatch(r"[-+\d]+", inner) else inner)
        elif item.tag not in SKIP_TAGS and "nonvisual-indicator" not in item.classes():
            block = item.tag in empty_page.BLOCK
            if block:
                parts.append("\n- " if item.tag == "li" else "\n")
            for child in item.children:
                walk(child)
            if block:
                parts.append("\n")

    walk(node)
    return "\n".join(line for line in map(tidy, "".join(parts).split("\n")) if line and line != "-")


def one(nodes: list, what: str) -> empty_page.Node:
    if len(nodes) != 1:
        raise ValueError(f"expected one {what}, found {len(nodes)}")
    return nodes[0]


def under(node: empty_page.Node, test: Callable[[empty_page.Node], bool]) -> list[empty_page.Node]:
    return [item for item in node.walk() if item is not node and test(item)]


def labelled(article: empty_page.Node) -> dict[str, empty_page.Node]:
    """The 'Label: value' rows of one register entry."""
    rows: dict[str, empty_page.Node] = {}
    for row in under(article, lambda n: n.tag == "div" and "row" in n.classes()):
        cells = [child for child in row.children if isinstance(child, empty_page.Node)]
        if len(cells) == 2 and "label" in cells[0].classes():
            name = text(cells[0]).rstrip(":").strip()
            if name in rows:
                raise ValueError(f"{name} is given twice")
            rows[name] = cells[1]
    return rows


def day(node: empty_page.Node) -> str:
    """ISO date of a <time>. Its machine-readable and displayed dates must agree."""
    stamp = one(under(node, lambda n: n.tag == "time"), "date")
    machine = datetime.strptime(stamp.get("datetime").strip()[:10], "%Y-%m-%d").date()
    if datetime.strptime(text(stamp), "%d %B %Y").date() != machine:
        raise ValueError(f"two different dates: {text(stamp)} and {machine}")
    return machine.isoformat()


def page_modified(markup: str) -> str | None:
    found = re.search(r'"dateModified":"(\d{4}-\d\d-\d\d)T', markup)
    return found[1] if found else None


# -- registers, 20 entries to a page ------------------------------------------------------------

class Register:
    """Every entry of one WorkSafe register listing, read page by page."""

    def __init__(self, path: str, entry: str, parse: Callable[[empty_page.Node], dict], query: dict[str, str] | None = None):
        self.path, self.entry, self.parse, self.query = path, entry, parse, query or {}
        self.url = BASE + path + ("?" + urlencode(self.query) if self.query else "")
        self.rows: list[dict] = []
        self.skipped: list[str] = []
        self.totals: list[int] = []
        self.gaps: list[int] = []  # how many entries short of a full page each page is
        self.options: dict[str, list[str]] = {}
        self.pages = self.missing = 0

    def read(self) -> "Register":
        start, seen = 0, set()
        while True:
            query = {**self.query, **({"start": str(start)} if start else {})}
            markup = fetch_page(BASE + self.path + ("?" + urlencode(query) if query else ""))
            self.pages += 1
            page = empty_page.read(markup)
            if not start:
                self._options(page)
            for name, value in self.query.items():
                if name in self.options and (value, True) not in page.field(name):
                    raise ValueError(f"the page does not show the {name} filter that was asked for")
            entries = page.find(f"div.result-set {self.entry}")
            summary = text(one(page.find("p.result-summary"), "result count"))
            if not entries:
                if start or not self.query:
                    raise ValueError("a register page came back without entries")
                empty_page.check(markup, region="div.results-wrapper", notice=EMPTY, damage=KNOWN_DAMAGE,
                                 fields=dict(self.query))
                self.totals.append(0)
                self.gaps.append(PAGE_SIZE)
                return self
            total = re.fullmatch(r"Found ([\d,]+) results?", summary)
            if not total:
                raise ValueError(f"unexpected result count: {summary[:80]}")
            self.totals.append(int(total[1].replace(",", "")))
            self.gaps.append(PAGE_SIZE - len(entries))
            for number, node in enumerate(entries, start + 1):
                try:
                    row = self.parse(node)
                except (ValueError, KeyError) as exc:
                    self.skipped.append(f"entry {number} ({self._name(node)}): {exc}")
                    continue
                if row["id"] in seen:
                    continue  # The order moved between two requests. Anything it hid shows up as missing.
                seen.add(row["id"])
                self.rows.append(row)
            following = self._next(page, start)
            if following is None:
                break
            if self.pages >= MAX_PAGES:
                raise ValueError(f"the register runs past {MAX_PAGES} pages")
            start = following
            time.sleep(PAUSE)
        if not self.rows:
            raise ValueError("no register entry could be read: " + "; ".join(self.skipped[:3]))
        self.missing = max(0, self.expected() - len(self.rows) - len(self.skipped))
        return self

    def expected(self) -> int:
        """How many entries the pages read so far promise in all. WorkSafe holds a few entries back from some pages, and lowers
        the count beside those pages by as many. A page that is short with no lower count has lost entries."""
        highest = max(self.totals)
        return highest - sum(min(highest - total, gap) for total, gap in zip(self.totals, self.gaps))

    @staticmethod
    def _name(node: empty_page.Node) -> str:
        heads = under(node, lambda n: n.tag in ("h1", "h2", "h3"))
        return (text(heads[0]) if heads else text(node))[:80] or "no title"

    def _options(self, page: empty_page.Page) -> None:
        for select in page.find("form select"):
            self.options[select.get("name")] = [
                tidy(option.get("value")) for option in under(select, lambda n: n.tag == "option") if option.get("value")]

    def _next(self, page: empty_page.Page, start: int) -> int | None:
        buttons = page.find("button.js-show_more_ajax")
        if not buttons:
            return None
        link = urlsplit(urljoin(BASE, one(buttons, "Show More button").get("data-link")))
        asked = parse_qs(link.query, keep_blank_values=True)
        wanted = {name: [value] for name, value in self.query.items()}
        following = asked.pop("start", [""])
        if link.netloc != HOST or link.path != self.path or asked != wanted or following != [str(start + PAGE_SIZE)]:
            raise ValueError("the Show More link leads somewhere unexpected")
        return start + PAGE_SIZE

    def meta(self) -> dict[str, Any]:
        """What was read, and whether anything is missing."""
        info: dict[str, Any] = {"register_entries_read": len(self.rows), "register_entries_stated": self.expected(),
                                "partial": bool(self.skipped or self.missing), "skipped_count": len(self.skipped),
                                "skipped": self.skipped}
        if self.missing:
            info["missing_count"] = self.missing
        if len(set(self.totals)) > 1:
            info["count_note"] = (f"WorkSafe's own counter differs between pages ({', '.join(map(str, self.totals))}), and its highest count can "
                                  "include entries that it does not show to the public. "
                                  f"{len(self.rows)} different entries are shown, and those were read.")
        return info

    def choice(self, name: str, asked: str | None) -> str | None:
        """The register's own spelling of a filter value. An unknown value is an error."""
        if asked is None:
            return None
        known = self.options.get(name) or []
        if not known:
            raise ValueError(f"the register no longer offers a {name} filter")
        exact = [value for value in known if plain(value) == plain(asked)]
        close = exact or [value for value in known if len(plain(asked)) > 1 and plain(value).startswith(plain(asked))]
        if len(close) == 1:
            return close[0]
        raise InputError(f"unknown value {asked!r}. Use one of: {', '.join(known)}")


# -- matching what was typed ----------------------------------------------------------------------

def plain(value: str) -> str:
    """Text for comparing: case, macrons, quotes and punctuation no longer matter."""
    value = unicodedata.normalize("NFKD", value.replace("&", " and "))
    value = "".join(c for c in value if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", re.sub("['’‘`]", "", value.casefold())).split())


def word_pattern(word: str) -> re.Pattern:
    """A word matches from its start ('heater' finds 'heaters'). One letter, or a word with a digit, must match whole,
    with any spaces or dashes inside it, so S206 does not find S2068 and LKK65 finds LKK-65."""
    if len(word) == 1 or any(c.isdigit() for c in word):
        return re.compile(r"(?<![a-z0-9])" + r"\s?".join(map(re.escape, word)) + r"(?![a-z0-9])")
    return re.compile(r"(?<![a-z0-9])" + re.escape(word[:-1] if len(word) > 3 and word.endswith("s") else word))


def words(query: str) -> list[str]:
    """'S-2068' is one identifier. 'fan heater' is two words."""
    found = []
    for piece in re.split(r"[\s/,;|]+", query):
        flat = plain(piece)
        found += [flat.replace(" ", "")] if any(c.isdigit() for c in flat) else flat.split()
    if not found:
        raise InputError("type a word or number to look for")
    return list(dict.fromkeys(found))


def hits(query: list[str], *texts: str | None) -> int:
    held = plain(" / ".join(t for t in texts if t))
    matched = {word for word in query if word_pattern(word).search(held)}
    # The model may be printed without the space the reader typed, e.g. S 2068.
    for left, right in zip(query, query[1:]):
        if left.isalpha() and right.isdigit() and word_pattern(left + right).search(held):
            matched.update((left, right))
    return len(matched)


# -- answering ------------------------------------------------------------------------------------

def base_meta(url: str, latest: str | None = None) -> dict[str, Any]:
    meta: dict[str, Any] = provenance(url, PUBLISHER, licence=LICENCE, latest_data=latest)
    when = datetime.fromisoformat(meta["retrieved_at"].replace("Z", "+00:00")).astimezone(nztime.NZ)
    meta["retrieved_at_nz"] = when.isoformat(timespec="seconds")
    return meta


def limited(rows: list, limit: int, meta: dict[str, Any]) -> list:
    shown = rows[:limit] if limit else rows
    meta.update(matched=len(rows), returned=len(shown), truncated=len(shown) < len(rows))
    return shown


def count(value: str) -> int:
    try:
        number = int(value)
    except ValueError:
        number = -1
    if number < 0:
        raise argparse.ArgumentTypeError("use a whole number, or 0 for all")
    return number


def show(value: Any, indent: str = "") -> str:
    if isinstance(value, bool):
        return "yes" if value else "no"
    if value is None or value == []:
        return "not given"
    if isinstance(value, dict):
        return "".join(f"\n{indent}  {key.replace('_', ' ')}: {show(item, indent + '  ')}" for key, item in value.items())
    if isinstance(value, list):
        if all(isinstance(item, str) and len(item) < 60 for item in value):
            return "; ".join(value)
        return "".join(f"\n{indent}  - {show(item, indent + '    ').strip()}" for item in value)
    return str(value).replace("\n", f"\n{indent}    ")


def print_text(answer: dict[str, Any]) -> None:
    meta = answer["meta"]
    if meta.get("partial"):
        print(f"PARTIAL ANSWER: {meta.get('skipped_count', 0)} entries could not be read, "
              f"{meta.get('missing_count', 0)} were not listed.")
    if not answer["results"]:
        print("Nothing matched.")
    for row in answer["results"]:
        print("\n".join(f"{key.replace('_', ' ')}: {show(value)}" for key, value in row.items()))
        print()
    for key, value in meta.items():
        if value in (None, False, 0, []) and key not in ("matched", "returned"):
            continue
        print(f"[{key.replace('_', ' ')}] {show(value)}")


def main(parser: Parser, argv: list[str] | None, source: str) -> int:
    """Each command sets run=function(args) -> (results, meta)."""
    argv = sys.argv[1:] if argv is None else list(argv)
    retry = None
    try:
        args = cli_args.parse(parser, argv)
        results, meta = args.run(args)
        answer, code = result_envelope(results, meta), 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.Blocked as exc:
        code, message, retry = 4, f"network error: WorkSafe refused the request: {exc}", exc.retry_after
    except nzfetch.UnexpectedReply as exc:
        code, message, retry = 6, f"WorkSafe's page has moved or changed: {exc}", exc.retry_after
    except nzfetch.FetchError as exc:
        code, message, retry = 5, f"network error: {exc}", exc.retry_after
    except (ValueError, KeyError, TypeError, IndexError) as exc:
        code, message = 6, f"WorkSafe's page or file is not in the expected format: {exc}"
    if code:
        answer = error_envelope(code, message, base_meta(source), retry_after=nzfetch.wait_with(code, retry))
    if "--json" in argv:
        print(json.dumps(answer, indent=2, ensure_ascii=False))
    elif code:
        print(f"error: {answer['error']['message']} [{source}]", file=sys.stderr)
    else:
        print_text(answer)
    return code
