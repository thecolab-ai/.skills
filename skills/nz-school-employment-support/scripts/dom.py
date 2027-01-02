#!/usr/bin/env python3
"""A small HTML tree with just enough to read headings, lists and tables in order (stdlib only)."""
from __future__ import annotations

import re
from collections.abc import Iterator
from html.parser import HTMLParser

VOID = frozenset("area base br col embed hr img input link meta param source track wbr".split())
BLOCK = frozenset("p br li ul ol dl dt dd div tr table section article details summary h1 h2 h3 h4 h5 h6 hr".split())
HIDDEN = frozenset("script style svg template noscript".split())
# A tag that ends an open one of these kinds, when the page leaves out the end tag.
CLOSES = {"li": ("li",), "p": ("p",), "tr": ("tr", "td", "th"), "td": ("td", "th"), "th": ("td", "th"), "dt": ("dt", "dd"), "dd": ("dt", "dd")}


class Node:
    def __init__(self, tag: str, attrs: dict[str, str | None]) -> None:
        self.tag, self.attrs = tag, attrs
        self.children: list[Node | str] = []

    @property
    def classes(self) -> list[str]:
        return (self.attrs.get("class") or "").split()

    def walk(self) -> Iterator["Node"]:
        for child in self.children:
            if isinstance(child, Node):
                yield child
                yield from child.walk()

    def all(self, *tags: str, cls: str | None = None) -> list["Node"]:
        return [n for n in self.walk() if (not tags or n.tag in tags) and (cls is None or cls in n.classes)]

    def _pieces(self) -> Iterator[str]:
        if self.tag in HIDDEN or "sr-only" in self.classes:
            return
        if self.tag in BLOCK:
            yield "\n"
        elif self.tag in ("td", "th"):
            yield " "
        for child in self.children:
            if isinstance(child, str):
                yield re.sub(r"\s+", " ", child)
            else:
                yield from child._pieces()
        if self.tag in BLOCK:
            yield "\n"

    def lines(self) -> list[str]:
        text = re.sub("[\u200b\u200e\ufeff]", "", "".join(self._pieces()))
        return [line for line in (" ".join(part.split()) for part in text.split("\n")) if line]

    def text(self) -> str:
        return " ".join(self.lines())

    def links(self) -> list[tuple[str, str]]:
        return [(a.text(), (a.attrs.get("href") or "").strip()) for a in self.all("a") if a.attrs.get("href")]


class _Tree(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = Node("", {})
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        for depth in range(len(self.stack) - 1, 0, -1):
            if self.stack[depth].tag in CLOSES.get(tag, ()):
                del self.stack[depth:]
                break
            if self.stack[depth].tag in ("table", "ul", "ol", "div", "dl"):
                break
        node = Node(tag, dict(attrs))
        self.stack[-1].children.append(node)
        if tag not in VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.stack[-1].children.append(Node(tag, dict(attrs)))

    def handle_endtag(self, tag):
        for depth in range(len(self.stack) - 1, 0, -1):
            if self.stack[depth].tag == tag:
                del self.stack[depth:]
                return

    def handle_data(self, data):
        self.stack[-1].children.append(data)


def parse(markup: str) -> Node:
    tree = _Tree()
    tree.feed(markup)
    tree.close()
    return tree.root


def row_nodes(table: Node) -> list[tuple[list[str], Node]]:
    """The cells of each row that holds any text, with the row itself."""
    found = [([cell.text() for cell in row.children if isinstance(cell, Node) and cell.tag in ("td", "th")], row)
             for row in table.all("tr")]
    return [(cells, row) for cells, row in found if any(cells)]


def rows(table: Node) -> list[list[str]]:
    return [cells for cells, _row in row_nodes(table)]


def blocks(node: Node) -> Iterator[tuple[str, str, Node]]:
    """Headings, paragraphs, list items and tables in page order, each once, as (tag, text, node)."""
    for child in node.children:
        if not isinstance(child, Node) or child.tag in HIDDEN:
            continue
        if child.tag in ("h1", "h2", "h3", "h4", "h5", "h6", "p", "li", "table"):
            text = child.text()
            if text:
                yield child.tag, text, child
        else:
            yield from blocks(child)
