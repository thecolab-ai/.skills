#!/usr/bin/env python3
"""Command line, fetching and HTML reading for this skill (stdlib only)."""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import unicodedata
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import cli_args  # noqa: E402
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

from provenance import error_envelope, provenance, result_envelope  # noqa: E402

VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
HIDDEN = {"script", "style", "template", "noscript", "svg"}
BLOCK = {"address", "article", "aside", "blockquote", "br", "caption", "dd", "div", "dl", "dt", "fieldset", "figure",
         "footer", "form", "h1", "h2", "h3", "h4", "h5", "h6", "header", "hr", "li", "main", "nav", "ol", "p",
         "section", "table", "tbody", "td", "tfoot", "th", "thead", "tr", "ul"}
# An opening tag on the left also ends these open tags, without leaving the tags in the last set.
ENDS = {"li": ({"li"}, {"ul", "ol", "table"}), "tr": ({"tr", "td", "th"}, {"table"}),
        "td": ({"td", "th"}, {"table", "tr"}), "th": ({"td", "th"}, {"table", "tr"}),
        "tbody": ({"thead", "tbody", "tr", "td", "th"}, {"table"}), "tfoot": ({"tbody", "tr", "td", "th"}, {"table"}),
        "option": ({"option"}, {"select"})}


class InputError(ValueError):
    """The question cannot be asked: exit 2."""


class SourceError(ValueError):
    """The source answered, but not in the form this skill knows: exit 6."""


class ArgumentParser(argparse.ArgumentParser):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, allow_abbrev=False, **kwargs)

    def error(self, message: str) -> None:
        raise InputError(message)


class Node:
    def __init__(self, tag: str, attrs: dict[str, str], parent: "Node | None"):
        self.tag, self.attrs, self.parent, self.items = tag, attrs, parent, []

    def get(self, name: str) -> str:
        return self.attrs.get(name) or ""

    def walk(self):
        for item in self.items:
            if isinstance(item, Node):
                yield item
                yield from item.walk()

    def all(self, *tags: str, cls: str = "") -> list["Node"]:
        return [n for n in self.walk() if (not tags or n.tag in tags) and (not cls or cls in n.get("class").split())]

    def up(self, *tags: str) -> "Node | None":
        node = self.parent
        while node and node.tag not in tags:
            node = node.parent
        return node

    def lines(self) -> list[str]:
        parts: list[str] = []

        def add(node: Node) -> None:
            for item in node.items:
                if isinstance(item, str):
                    parts.append(re.sub(r"\s+", " ", item))
                elif item.tag not in HIDDEN:
                    edge = "\n" if item.tag in BLOCK else ""
                    parts.append(edge)
                    add(item)
                    parts.append(edge)

        add(self)
        return [clean(line) for line in "".join(parts).split("\n") if clean(line)]

    def text(self) -> str:
        return " ".join(self.lines())


class _Tree(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = self.here = Node("", {}, None)
        self.ended = False

    def handle_starttag(self, tag, attrs):
        closes, stops = ENDS.get(tag, ((), ()))
        node, last = self.here, None
        while node.parent and node.tag not in stops:
            if node.tag in closes:
                last = node
            node = node.parent
        if last:
            self.here = last.parent
        new = Node(tag, {k: v or "" for k, v in attrs}, self.here)
        self.here.items.append(new)
        if tag not in VOID:
            self.here = new

    def handle_startendtag(self, tag, attrs):
        if tag in VOID:
            self.handle_starttag(tag, attrs)
        else:
            self.here.items.append(Node(tag, {k: v or "" for k, v in attrs}, self.here))

    def handle_endtag(self, tag):
        self.ended |= tag == "html"
        node = self.here
        while node.parent and node.tag != tag:
            if node.tag == "table" and tag != "html":
                return
            node = node.parent
        if node.parent:
            self.here = node.parent

    def handle_data(self, data):
        self.here.items.append(data)


def read(markup: str) -> Node:
    """The page as a tree. A page that stops before </html> is refused as cut off."""
    tree = _Tree()
    tree.feed(markup)
    tree.close()
    if not tree.ended:
        raise SourceError("the page is cut off: it has no closing html tag")
    return tree.root


def grid(table: Node) -> list[list[Node]]:
    """The table's own rows, with merged cells repeated in each place they cover."""
    rows: list[list[Node]] = []
    held: dict[int, list] = {}
    for tr in (n for n in table.all("tr") if n.up("table") is table):
        row: list[Node] = []
        cells = [n for n in tr.items if isinstance(n, Node) and n.tag in ("td", "th")]
        while cells or len(row) in held:
            if len(row) in held:
                held_cell = held[len(row)]
                held_cell[1] -= 1
                if not held_cell[1]:
                    del held[len(row)]
                row.append(held_cell[0])
                continue
            cell = cells.pop(0)
            across, down = (int(cell.get(k)) if cell.get(k).isdigit() else 1 for k in ("colspan", "rowspan"))
            for _ in range(max(1, min(across, 50))):
                if down > 1:
                    held[len(row)] = [cell, down - 1]
                row.append(cell)
        rows.append(row)
    return rows


def clean(text: str) -> str:
    return " ".join(re.sub("[\u200b\ufeff\u00ad]", "", text).split())


def words(text: str) -> list[str]:
    """Lower-case words without macrons or punctuation, for matching names."""
    plain = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
    return re.findall(r"[a-z0-9]+", re.sub("['\u2018\u2019]", "", plain.casefold()).replace("&", " and "))


def matches(query: str, name: str) -> bool:
    """Every query word starts a word of the name; words of one or two letters must match whole."""
    have = words(name)
    asked = words(query)
    return bool(asked) and all(any(w == h or len(w) > 2 and h.startswith(w) for h in have) for w in asked)


def number(text: str) -> float | int:
    """A published figure such as 1,234 or 4.50%. Anything else is refused."""
    found = re.fullmatch(r"([+-]?)\$?\s*(\d{1,3}(?:,\d{3})+|\d+)?(\.\d+)?\s*%?", clean(text).replace("\u2212", "-"))
    if not found or not (found[2] or found[3]):
        raise SourceError(f"not a number: {text!r}")
    value = found[1] + (found[2] or "0").replace(",", "") + (found[3] or "")
    return float(value) if found[3] else int(value)


def day(text: str, *formats: str) -> str:
    """A published date as ISO, or SourceError."""
    text = re.sub(r"(?<=\d)(st|nd|rd|th)\b", "", clean(text))
    for form in formats or ("%d %B %Y", "%d %b %Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(text, form).date().isoformat()
        except ValueError:
            pass
    raise SourceError(f"not a date: {text!r}")


def today():
    return datetime.now(NZ).date()


_last: dict[str, float] = {}


def fetch(url: str, hosts, *, pause: float = 1, max_bytes: int = 5_000_000, **kw) -> tuple[bytes, str]:
    """One request at a time, `pause` seconds apart for each host. Returns the body and the final address."""
    host = urlsplit(url).hostname or ""
    if host in _last:
        time.sleep(max(0.0, _last[host] + pause - time.monotonic()))
    try:
        body, _, final = nzfetch.fetch_bytes(url, timeout=kw.pop("timeout", 20), max_bytes=max_bytes,
                                             allowed_hosts=set(hosts), expect_json=kw.pop("expect_json", False), **kw)
    finally:
        _last[host] = time.monotonic()
    return body, final


def page(url: str, hosts, **kw) -> Node:
    return read(fetch(url, hosts, same_page=True, **kw)[0].decode("utf-8", "replace"))


def each(items, get) -> tuple[list, list[str]]:
    """Ask for each item in turn. Some may fail: they are named. If none works, the first failure is raised."""
    done, failed, first = [], [], None
    for item in items:
        if isinstance(first, nzfetch.Blocked):
            failed.append(f"{item}: not asked, because the source is blocking requests")
            continue
        try:
            done.append((item, get(item)))
        except (nzfetch.FetchError, ValueError) as exc:
            if isinstance(exc, InputError):
                raise
            first = exc if isinstance(exc, nzfetch.Blocked) else (first or exc)
            failed.append(f"{item}: {exc}")
    if first and not done:
        raise first
    return done, failed


def local(stamp: str) -> str:
    """A UTC stamp in New Zealand time, for people."""
    return datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone(NZ).strftime("%-d %b %Y %-I:%M %p %Z")


def run(argv, build, show, *, source_url: str, publisher: str, licence: str) -> int:
    """Parse, answer and print. Each command returns its rows and extra provenance fields."""
    argv = list(sys.argv[1:] if argv is None else argv)
    meta = provenance(source_url, publisher, licence=licence)

    def failed(code: int, message: str, retry_after: str | None = None) -> int:
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, meta, retry_after=retry_after), indent=2, ensure_ascii=False))
        else:
            print(f"error: {message}", file=sys.stderr)
        return code

    try:
        args = cli_args.parse(build(), argv)
        rows, extra = args.func(args)
    except InputError as exc:
        return failed(2, str(exc))
    except nzfetch.Blocked as exc:
        return failed(4, f"network error: blocked: {exc}", exc.retry_after)
    except (nzfetch.UnexpectedReply, nzfetch.ResponseTooLarge) as exc:
        return failed(6, f"source schema changed: {exc}")
    except nzfetch.FetchError as exc:
        return failed(5, f"network error: {exc}", exc.retry_after)
    except (ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
        return failed(6, f"source schema changed: {exc if isinstance(exc, ValueError) else repr(exc)}")
    meta = provenance(source_url, publisher, licence=licence)
    meta.update({"partial": False, "returned": len(rows), **extra})
    if "--json" in argv:
        print(json.dumps(result_envelope(rows, meta), indent=2, ensure_ascii=False))
        return 0
    show(rows, meta)
    if meta["partial"]:
        print("PARTIAL ANSWER")
    for note in [*meta.get("warnings", []), *([meta["note"]] if meta.get("note") else [])]:
        print(f"Note: {note}")
    print(f"Source: {publisher}, {meta['source_url']}")
    print(f"Data date: {meta.get('latest_data', 'not stated by the source')}. Retrieved {local(meta['retrieved_at'])}.")
    return 0


def command(sub, name: str, func, text: str) -> argparse.ArgumentParser:
    parser = sub.add_parser(name, help=text, description=text)
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    parser.set_defaults(func=func)
    return parser


def limit(value: str) -> int:
    if not value.isdigit() or not 1 <= int(value) <= 1000:
        raise argparse.ArgumentTypeError("must be a whole number from 1 to 1000")
    return int(value)
