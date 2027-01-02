"""Read one public page into a small element tree and run the CLI around it (stdlib only)."""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
import unicodedata
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

from provenance import error_envelope, provenance

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

VOID = frozenset("area base br col embed hr img input link meta param source track wbr".split())
INLINE = frozenset("a abbr b bdi cite code em i mark small span strong sub sup u wbr".split())
UNSEEN = frozenset("script style template noscript svg head".split())
# An opening tag on the left ends an open element on the right that HTML lets a page leave unclosed.
ENDS = {"li": {"li"}, "p": {"p"}, "tr": {"tr", "td", "th"}, "td": {"td", "th"}, "th": {"td", "th"},
        "dt": {"dt", "dd"}, "dd": {"dt", "dd"}, "option": {"option"}}
STOPS = frozenset("ul ol table dl div section select tbody thead tfoot".split())


class InputError(ValueError):
    """The question cannot be answered as asked. Exit 2."""


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


class Node:
    def __init__(self, tag: str, attrs: dict[str, str] | None = None, parent: Node | None = None):
        self.tag, self.attrs, self.parent = tag, attrs or {}, parent
        self.children: list[Node | str] = []

    def __getitem__(self, name: str) -> str:
        return self.attrs.get(name, "")

    def walk(self):
        for child in self.children:
            if isinstance(child, Node):
                yield child
                yield from child.walk()

    def all(self, tags: str = "", cls: str = "") -> list[Node]:
        """Descendants with one of the space-separated tag names and the class, in page order."""
        names = tags.split()
        return [n for n in self.walk() if (not names or n.tag in names) and (not cls or cls in n["class"].split())]

    def one(self, tags: str = "", cls: str = "", default: bool = False) -> Node | None:
        found = self.all(tags, cls)
        if len(found) != 1 and not (default and not found):
            raise ValueError(f"expected one {tags or 'element'}{'.' + cls if cls else ''}, found {len(found)}")
        return found[0] if found else None

    def _raw(self) -> str:
        parts = []
        for child in self.children:
            if isinstance(child, str):
                parts.append(child)
            elif child.tag not in UNSEEN:
                parts.append(child._raw() if child.tag in INLINE else f" {child._raw()} ")
        return "".join(parts)

    def text(self) -> str:
        return " ".join(self._raw().replace("\u200b", "").split())


class _Tree(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = self.open = Node("")

    def handle_starttag(self, tag, attrs):
        ends, node = ENDS.get(tag, set()), self.open
        while node.parent and node.tag not in STOPS:
            if node.tag in ends:
                self.open = node.parent
            node = node.parent
        node = Node(tag, {k: v or "" for k, v in attrs}, self.open)
        self.open.children.append(node)
        if tag not in VOID:
            self.open = node

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.open = self.open.parent

    def handle_endtag(self, tag):
        node = self.open
        while node.parent and node.tag != tag:
            node = node.parent
        if node.parent:
            self.open = node.parent

    def handle_data(self, data):
        self.open.children.append(data)


def tree(page: str) -> Node:
    """The page as elements. A page cut short, or not decoded as text, is refused."""
    if "</html>" not in page[-4000:].lower():
        raise ValueError("the page is cut short")
    parser = _Tree()
    parser.feed(page)
    parser.close()
    return parser.root


def plain(text: str) -> str:
    """Text for comparing only: case, macrons, quotes, dashes and spacing no longer matter."""
    text = unicodedata.normalize("NFKD", html.unescape(text).casefold())
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = re.sub("['\u02bb\u02bc\u2018\u2019`]", "", text)
    return " ".join(re.sub(r"[^\w$&+/.]+", " ", text).split())


def matches(query: str, *fields: str | None) -> bool:
    """Every word of the query begins a word of the fields."""
    words = " " + plain(" ".join(f for f in fields if f)).replace("/", " / ")
    return all(" " + word in words for word in plain(query).replace("/", " / ").split())


def query_text(value: str) -> str:
    """An argparse type: a query must hold a letter or number, or it would match everything."""
    if not re.search(r"\w", value):
        raise argparse.ArgumentTypeError("give at least one letter or number to look for")
    return " ".join(value.split())


def choice(value: str, options: list[str], what: str) -> str:
    """The listed option meant by *value*: exact after folding, or the only one that contains it."""
    exact = [o for o in options if plain(o) == plain(value)]
    near = exact or [o for o in options if plain(value) and plain(value) in plain(o)]
    if len(near) != 1:
        problem = "matches more than one" if near else "unknown"
        raise InputError(f"{problem} {what}: {value!r}. Use one of: {'; '.join(near or options)}")
    return near[0]


def get(url: str, hosts: set[str], *, max_bytes: int = 4_000_000) -> tuple[bytes, str]:
    """One page, exactly the address asked for, with the time it was retrieved."""
    body, _, _ = nzfetch.fetch_bytes(url, timeout=20, expect_json=False, allowed_hosts=hosts,
                                     same_page=True, max_bytes=max_bytes)
    return body, datetime.now(timezone.utc).isoformat(timespec="seconds")


def get_tree(url: str, hosts: set[str]) -> tuple[Node, str]:
    body, when = get(url, hosts)
    return tree(body.decode("utf-8")), when


def visible_date(text: str, *formats: str) -> str:
    """An ISO date from the words shown on the page. A stated weekday must agree."""
    text = " ".join(text.replace(",", " ").split())
    for form in formats or ("%d %b %Y", "%d %B %Y"):
        try:
            when = datetime.strptime(text, form)
        except ValueError:
            continue
        if "%a" in form.lower() and when.strftime("%a").lower() != text[:3].lower():
            raise ValueError(f"weekday and date disagree: {text!r}")
        return when.date().isoformat()
    raise ValueError(f"unreadable date: {text!r}")


def run(argv: list[str], build, show, *, source: str, publisher: str, licence: str) -> int:
    """Parse, look up, print. ``build`` returns the parser; each command sets ``lookup``.

    ``lookup(args)`` returns ``(results, facts)``. ``facts`` holds ``source_url``, ``retrieved_at``
    and anything else for ``meta``. ``show(results, meta)`` yields lines of text.
    """
    wants_json = "--json" in argv
    asked = {"url": source}
    try:
        args = build().parse_args(argv)
        args.asked = asked
        results, facts = args.lookup(args)
    except InputError as exc:
        code, message, wait = 2, str(exc), None
    except nzfetch.Blocked as exc:
        code, message, wait = 4, f"network error: blocked: {exc}", exc.retry_after
    except nzfetch.UnexpectedReply as exc:
        code, message, wait = 6, f"the source rejected the request, its address may have changed: {exc}", exc.retry_after
    except nzfetch.FetchError as exc:
        code, message, wait = 5, f"network error: {exc}", exc.retry_after
    except (ValueError, LookupError, AttributeError) as exc:
        code, message, wait = 6, f"the source page has changed and could not be read: {exc}", None
    else:
        facts = dict(facts)
        meta: dict = dict(provenance(facts.pop("source_url"), publisher, licence=licence,
                                     latest_data=facts.pop("latest_data", None), retrieved_at=facts.pop("retrieved_at")))
        meta.update(facts)
        if wants_json:
            print(json.dumps({"meta": meta, "results": results}, indent=2, ensure_ascii=False))
            return 0
        for line in show(results, meta):
            print(line)
        if meta.get("partial"):
            print(f"\nPARTIAL: {meta['skipped_count']} entries could not be read and are missing above:")
            for entry in meta["skipped"]:
                print(f"  - {entry}")
        for warning in meta.get("warnings", []):
            print(f"\nNote: {warning}")
        print(f"\nSource: {meta['source_url']} ({publisher})")
        dated = f"Data date: {meta['latest_data']}. " if meta.get("latest_data") else ""
        print(f"{dated}Retrieved {meta['retrieved_at']} (UTC). {licence}")
        return 0
    if wants_json:
        meta = provenance(asked["url"], publisher)
        print(json.dumps(error_envelope(code, message, meta, retry_after=nzfetch.wait_with(code, wait)),
                         indent=2, ensure_ascii=False))
    else:
        print(message, file=sys.stderr)
    return code


def skips(skipped: list[str]) -> dict:
    """The meta entries that say whether every record on the page was read."""
    return {"partial": bool(skipped), "skipped_count": len(skipped), "skipped": skipped}
