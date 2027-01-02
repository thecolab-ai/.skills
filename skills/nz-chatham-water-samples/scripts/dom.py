#!/usr/bin/env python3
"""A small HTML tree: enough to read a page by tag, class and id, leaving out hidden parts."""
from __future__ import annotations

from html.parser import HTMLParser
import re

VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
BLOCK = {"address", "article", "aside", "blockquote", "br", "dd", "div", "dl", "dt", "figure", "footer", "form",
         "h1", "h2", "h3", "h4", "h5", "h6", "header", "hr", "li", "main", "nav", "ol", "p", "section", "table",
         "tbody", "td", "th", "thead", "tr", "ul"}
SILENT = {"script", "style", "svg", "template", "noscript"}
# An opening tag on the left ends an open tag on the right, back to the nearest container.
ENDS = {"li": {"li"}, "dt": {"dt", "dd"}, "dd": {"dt", "dd"}, "tr": {"tr", "td", "th"}, "td": {"td", "th"},
        "th": {"td", "th"}, "tbody": {"thead", "tbody", "tr", "td", "th"}}
CONTAINERS = {"ul", "ol", "dl", "table"}


class Node:
    def __init__(self, tag, attrs=(), parent=None):
        self.tag, self.attrs, self.parent, self.children = tag, dict(attrs), parent, []

    def classes(self):
        return (self.attrs.get("class") or "").split()

    def hidden(self):
        style = re.sub(r"\s", "", self.attrs.get("style") or "").lower()
        return "hidden" in self.attrs or "display:none" in style or any(c.endswith("--hidden") for c in self.classes())

    def walk(self):
        """Every visible element below this one, in page order."""
        for child in self.children:
            if isinstance(child, Node) and not child.hidden():
                yield child
                yield from child.walk()

    def all(self, tag=None, cls=None, id=None):
        return [n for n in self.walk() if (tag is None or n.tag == tag) and (cls is None or cls in n.classes())
                and (id is None or n.attrs.get("id") == id)]

    def one(self, tag=None, cls=None, id=None):
        found = self.all(tag, cls, id)
        return found[0] if found else None

    def _pieces(self):
        for child in self.children:
            if isinstance(child, str):
                yield child
            elif child.tag not in SILENT and not child.hidden():
                gap = " " if child.tag in BLOCK else ""
                yield gap
                yield from child._pieces()
                yield gap

    def text(self):
        return " ".join("".join(self._pieces()).replace("\u200b", "").split())


class _Builder(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = self.at = Node("#root")

    def handle_starttag(self, tag, attrs):
        if tag in ENDS:
            node = self.at
            while node.parent and node.tag not in CONTAINERS:
                if node.tag in ENDS[tag]:
                    self.at = node.parent
                node = node.parent
        elif tag in BLOCK - {"br"} and self.at.tag == "p":
            self.at = self.at.parent
        node = Node(tag, attrs, self.at)
        self.at.children.append(node)
        if tag not in VOID:
            self.at = node

    def handle_startendtag(self, tag, attrs):
        self.at.children.append(Node(tag, attrs, self.at))

    def handle_endtag(self, tag):
        node = self.at
        while node.parent and node.tag != tag:
            node = node.parent
        if node.parent:
            self.at = node.parent

    def handle_data(self, data):
        self.at.children.append(data)


def parse(page):
    builder = _Builder()
    builder.feed(page)
    builder.close()
    return builder.root
