"""A small HTML tree, read with the standard library parser."""
from __future__ import annotations

import re
from html.parser import HTMLParser

VOID = frozenset("area base br col embed hr img input link meta param source track wbr".split())
HIDDEN = frozenset("script style template noscript svg".split())
BLOCKS = frozenset("address article aside blockquote br button dd div dl dt figure footer form h1 h2 h3 h4 h5 h6 "
                   "header hr li main nav ol p section table tbody td th thead tr ul".split())
ICON = "material-icons"


class Node:
    def __init__(self, tag, attrs=(), parent=None):
        self.tag, self.parent, self.kids = tag, parent, []
        self.attrs = {name: value or "" for name, value in attrs}
        self.classes = frozenset(self.attrs.get("class", "").split())

    def walk(self):
        for kid in self.kids:
            if isinstance(kid, Node):
                yield kid
                yield from kid.walk()

    def all(self, tag=None, cls=None):
        """Every descendant with this tag and/or class, in page order."""
        return [n for n in self.walk() if (tag is None or n.tag == tag) and (cls is None or cls in n.classes)]

    def first(self, tag=None, cls=None):
        return next(iter(self.all(tag, cls)), None)

    def _pieces(self):
        for kid in self.kids:
            if isinstance(kid, str):
                yield kid
            elif kid.tag not in HIDDEN and not any(c.startswith(ICON) for c in kid.classes):
                edge = "\n" if kid.tag in BLOCKS else ""
                yield edge
                yield from kid._pieces()
                yield edge

    def lines(self):
        """Visible text, one entry per block."""
        found = (" ".join(line.split()) for line in "".join(self._pieces()).split("\n"))
        return [line for line in found if line]

    def text(self):
        return " ".join(self.lines())


class _Builder(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = self.at = Node("#root")

    def handle_starttag(self, tag, attrs):
        node = Node(tag, attrs, self.at)
        self.at.kids.append(node)
        if tag not in VOID:
            self.at = node

    def handle_startendtag(self, tag, attrs):
        self.at.kids.append(Node(tag, attrs, self.at))

    def handle_endtag(self, tag):
        node = self.at
        while node is not self.root and node.tag != tag:
            node = node.parent
        if node is not self.root:
            self.at = node.parent

    def handle_data(self, data):
        # Line breaks in the source are only spaces. Blocks make the lines.
        self.at.kids.append(re.sub(r"\s+", " ", data))


def parse(body):
    """The page as a tree. A page that stops before its end tag is refused."""
    if "</html>" not in body[-2000:].lower():
        raise ValueError("The page is incomplete")
    builder = _Builder()
    builder.feed(body)
    builder.close()
    return builder.root
