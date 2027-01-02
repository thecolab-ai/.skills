#!/usr/bin/env python3
"""Read headings, paragraphs, list items and tables from an IPONZ web page (stdlib only)."""
from __future__ import annotations

import re
from html.parser import HTMLParser

VOID = frozenset("area base br col embed hr img input link meta param source track wbr".split())
UNSEEN = frozenset("script style template noscript head svg".split())
BLOCK = frozenset("p div ul ol li table tr td th h1 h2 h3 h4 h5 h6 br section".split())
# Opening one of these ends an open one of the listed tags, up to the boundary tag.
ENDS = {"td": ({"td", "th"}, {"table"}), "th": ({"td", "th"}, {"table"}), "tr": ({"tr"}, {"table"}),
        "thead": ({"thead", "tbody"}, {"table"}), "tbody": ({"thead", "tbody"}, {"table"}),
        "li": ({"li"}, {"ul", "ol"}),
        **{tag: ({"p"}, {"td", "th", "li", "div"}) for tag in "p div ul ol table h1 h2 h3 h4 h5 h6".split()}}


class Node:
    def __init__(self, tag, attrs=()):
        self.tag, self.attrs, self.children = tag, {k: v or "" for k, v in attrs}, []

    def walk(self):
        yield self
        for child in self.children:
            if isinstance(child, Node):
                yield from child.walk()

    def all(self, *tags):
        return [n for n in self.walk() if n is not self and n.tag in tags]

    def hidden(self):
        style = re.sub(r"\s", "", self.attrs.get("style", "")).lower()
        return self.tag in UNSEEN or "hidden" in self.attrs or "display:none" in style

    def text(self):
        out = []

        def add(node):
            for child in node.children:
                if isinstance(child, str):
                    out.append(child)
                elif not child.hidden():
                    space = " " if child.tag in BLOCK else ""
                    out.append(space)
                    add(child)
                    out.append(space)
        add(self)
        return " ".join("".join(out).split())


class _Builder(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("root")
        self.open = [self.root]

    def handle_starttag(self, tag, attrs):
        ended, boundary = ENDS.get(tag, ((), ()))
        for i in range(len(self.open) - 1, 0, -1):
            if self.open[i].tag in ended:
                del self.open[i:]
                break
            if self.open[i].tag in boundary:
                break
        node = Node(tag, attrs)
        self.open[-1].children.append(node)
        if tag not in VOID:
            self.open.append(node)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        for i in range(len(self.open) - 1, 0, -1):
            if self.open[i].tag == tag:
                del self.open[i:]
                return

    def handle_data(self, data):
        self.open[-1].children.append(data)


def content(page: str) -> Node:
    """The page's own text area, without menus, share buttons and the footer."""
    builder = _Builder()
    builder.feed(page)
    builder.close()
    areas = [n for n in builder.root.walk() if n.tag == "div" and "content-wrapper" in n.attrs.get("class", "").split()]
    if len(areas) != 1:
        raise ValueError(f"expected one content area on the page, found {len(areas)}")
    return areas[0]


def blocks(area: Node):
    """Yield (kind, node) in page order: h2 to h4, p, li, table, and div for a block of loose text."""
    for child in area.children:
        if not isinstance(child, Node) or child.hidden():
            continue
        if child.tag in {"h2", "h3", "h4", "p", "table"}:
            yield child.tag, child
        elif child.tag in {"ul", "ol"}:
            for item in child.children:
                if isinstance(item, Node) and item.tag == "li" and not item.hidden():
                    yield "li", item
        else:
            yield from blocks(child)


def table_rows(table: Node):
    """Each row as its list of cells. Rows of a table inside a cell are not mixed in."""
    if any(n.tag == "table" for n in table.walk() if n is not table):
        raise ValueError("a table inside a table")
    return [[c for c in row.children if isinstance(c, Node) and c.tag in {"td", "th"}] for row in table.all("tr")]
