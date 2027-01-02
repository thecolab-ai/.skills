"""Read one page of MAP, the Ministry of Social Development's public policy manual.

A page's #content holds headings, paragraphs, lists and tables. Everything readable in it
is kept, in order, so that a condition or exception is never dropped without a trace.
"""
from __future__ import annotations

from datetime import date
from html.parser import HTMLParser
from pathlib import Path
import re
import sys
import time
import unicodedata
from urllib.parse import urljoin, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "map.workandincome.govt.nz"
ROOT = "https://map.workandincome.govt.nz"
PUBLISHER = "Ministry of Social Development"
LICENCE = "CC BY 4.0. Attribute the Ministry of Social Development."

VOID = {"br", "img", "hr", "meta", "link", "input", "col", "area", "base", "wbr", "source"}
RAW = {"script", "style", "template", "noscript"}
BLOCKS = {"p", "div", "ul", "ol", "li", "table", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "dl", "dt", "dd", "pre"}
SKIP_CLASS = {"contents-button", "top-link", "hr"}
SKIP_ID = {"content-title-head", "content-title-head-hr", "content-title-foot", "related-col-wrap", "above-pannel"}
CLOSES = {"p": {"p"}, "li": {"li"}, "tr": {"tr", "td", "th"}, "td": {"td", "th"}, "th": {"td", "th"}}
STOPS = {"p": {"td", "th", "li", "div", "table"}, "li": {"ul", "ol"}, "tr": {"table"}, "td": {"tr", "table"}, "th": {"tr", "table"}}


class PageError(ValueError):
    """The page is not the policy page that was asked for, or its layout changed."""


class Node:
    def __init__(self, tag, attrs=(), parent=None):
        self.tag, self.attrs, self.parent, self.children = tag, dict(attrs), parent, []

    def walk(self):
        for child in self.children:
            if isinstance(child, Node):
                yield child
                yield from child.walk()

    def hidden(self):
        style = re.sub(r"\s", "", self.attrs.get("style") or "").lower()
        return "hidden" in self.attrs or "display:none" in style or "visibility:hidden" in style


class Tree(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = self.here = Node("root")
        self.raw = None

    def handle_starttag(self, tag, attrs):
        if self.raw:
            return
        if tag in RAW:
            self.raw = tag
            return
        if tag in CLOSES:
            node = self.here
            while node.parent and node.tag not in STOPS[tag]:
                if node.tag in CLOSES[tag]:
                    self.here = node.parent
                    break
                node = node.parent
        node = Node(tag, attrs, self.here)
        self.here.children.append(node)
        if tag not in VOID:
            self.here = node

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID and tag not in RAW:
            self.here = self.here.parent

    def handle_endtag(self, tag):
        if self.raw:
            if tag == self.raw:
                self.raw = None
            return
        node = self.here
        while node.parent:
            if node.tag == tag:
                self.here = node.parent
                return
            node = node.parent

    def handle_data(self, data):
        if not self.raw:
            self.here.children.append(data)


def squash(text):
    return " ".join(text.split())


def raw_text(node):
    parts = []
    for child in node.children:
        if isinstance(child, str):
            parts.append(child)
        elif child.tag == "br":
            parts.append(" ")
        elif not child.hidden():
            gap = " " if child.tag in BLOCKS or child.tag in ("tr", "td", "th") else ""
            parts.append(gap + raw_text(child) + gap)
    return "".join(parts)


def text_of(node):
    return squash(raw_text(node))


def cell_text(cell):
    """A cell on one line. Separate paragraphs and list items are parted by a semicolon."""
    reader = Reader("", "", break_lines=False)
    reader.read(cell)
    lines = [re.sub(r"^\s*(?:- )?", "", line) for section in reader.sections for line in [section["heading"], *section["lines"]] if line]
    text = ""
    for line in lines:
        text += ("" if not text else " " if text[-1] in ".:;,?!" or line[0] == "(" else "; ") + line
    return text


def span(cell, name):
    value = (cell.attrs.get(name) or "1").strip()
    if not value.isdigit() or not 1 <= int(value) <= 60:
        raise PageError(f"unreadable table {name} {value!r}")
    return int(value)


def grid(table):
    """Rows of text with every merged cell repeated in each place it covers."""
    rows, held = [], {}
    lines = [n for n in table.walk() if n.tag == "tr" and owner(n) is table
             and not n.hidden() and not n.parent.hidden()]
    for line in lines:
        row, col = [], 0
        cells = [c for c in line.children if isinstance(c, Node) and c.tag in ("td", "th") and not c.hidden()]
        while cells or col in held:
            if col in held:
                text, left = held.pop(col)
                row.append(text)
                if left > 1:
                    held[col] = (text, left - 1)
                col += 1
                continue
            cell = cells.pop(0)
            text, down = cell_text(cell), span(cell, "rowspan")
            for _ in range(span(cell, "colspan")):
                row.append(text)
                if down > 1:
                    held[col] = (text, down - 1)
                col += 1
        if any(row):
            rows.append(row)
    return rows


def owner(node):
    while node.parent and node.tag != "table":
        node = node.parent
    return node


class Reader:
    """Turn #content into sections of lines, tables and links, in page order."""

    def __init__(self, url, title, break_lines=True):
        self.url, self.sections, self.break_lines = url, [], break_lines
        self.start(title, 1)

    def start(self, heading, level):
        self.now = {"heading": heading, "level": level, "lines": [], "tables": [], "links": []}
        self.sections.append(self.now)

    def line(self, text, mark=""):
        text = squash(text)
        if text:
            self.now["lines"].append(mark + text)
            return True
        return False

    def link(self, node):
        href, text = (node.attrs.get("href") or "").strip(), text_of(node)
        if text and href and not href.startswith(("#", "javascript:", "mailto:")):
            entry = {"text": text, "url": urljoin(self.url, href)}
            if entry not in self.now["links"]:
                self.now["links"].append(entry)

    def read(self, node, depth=0, mark=""):
        """Read a block. `mark` is the bullet that its first line still has to carry."""
        run = []

        def flush():
            nonlocal mark
            if self.line("".join(run), mark):
                mark = "  " * depth
            run.clear()

        for child in node.children:
            if isinstance(child, str):
                run.append(child)
                continue
            if (child.hidden() or child.attrs.get("id") in SKIP_ID
                    or SKIP_CLASS & set((child.attrs.get("class") or "").split())):
                continue
            tag = child.tag
            if tag == "br" and self.break_lines:
                flush()
            elif tag == "br":
                run.append(" ")
            elif re.fullmatch("h[1-6]", tag):
                flush()
                if text_of(child):
                    self.start(text_of(child), int(tag[1]))
                    self.inline_links(child)
            elif tag in ("ul", "ol"):
                flush()
                number = 0
                for item in child.children:
                    if isinstance(item, str):
                        self.line(item, "  " * depth)
                    elif item.tag == "li" and not item.hidden():
                        number += 1
                        bullet = f"{number}. " if tag == "ol" else "- "
                        self.read(item, depth + 1, "  " * depth + bullet)
                    elif item.tag != "li":
                        self.read(item, depth, "  " * depth)
            elif tag == "table":
                flush()
                rows = grid(child)
                if rows:
                    self.now["tables"].append(rows)
                    self.now["lines"].append("  " * depth + f"[table {len(self.now['tables'])}]")
                self.inline_links(child)
            elif tag in BLOCKS or any(n.tag in BLOCKS for n in child.walk()):
                flush()
                self.read(child, depth, mark)
                if self.now["lines"]:
                    mark = "  " * depth
            else:
                run.append(raw_text(child))
                if tag == "a":
                    self.link(child)
                self.inline_links(child)
        flush()

    def inline_links(self, node):
        for child in node.walk():
            if child.tag == "a":
                self.link(child)


def parse(markup, url):
    """The page's title, dates and sections. Raises PageError if it is not a whole policy page."""
    if "\ufffd" in markup:
        raise PageError("the page has unreadable characters")
    if "</html>" not in markup.lower():
        raise PageError("the page was cut short")
    tree = Tree()
    tree.feed(markup)
    tree.close()
    found = [n for n in tree.root.walk() if n.tag == "div" and n.attrs.get("id") == "content"]
    if len(found) != 1:
        raise PageError("the policy text is not where it used to be")
    content = found[0]
    titles = [text_of(n) for n in content.walk() if n.tag == "h1"]
    if len(titles) != 1 or not titles[0]:
        raise PageError("the page has no single title")
    dates = {n.attrs.get("name"): (n.attrs.get("content") or "").strip()
             for n in tree.root.walk() if n.tag == "meta" and (n.attrs.get("name") or "").startswith("DC.Date.")}
    modified = dates.get("DC.Date.modified", "")
    try:
        modified = date.fromisoformat(modified).isoformat() if re.fullmatch(r"20\d\d-\d\d-\d\d", modified) else None
    except ValueError:
        modified = None
    reader = Reader(url, titles[0])
    for node in list(content.walk()):
        if node.tag == "h1":
            node.children = []
    reader.read(content)
    sections = [s for s in reader.sections if s["lines"] or s["links"] or s["level"] > 1]
    if not any(s["lines"] for s in sections):
        raise PageError("the page has no text")
    return {"title": titles[0], "url": url, "page_modified": modified, "sections": sections, "content": content}


def fetch(url):
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.hostname != HOST:
        raise PageError("that address is not in the public policy manual")
    return nzfetch.fetch_text(url, timeout=20, allowed_hosts={HOST}, same_page=True, max_bytes=5_000_000)


def page(url):
    """Fetch and read a page. The site now and then sends an unusable reply, so one of those is asked for again."""
    try:
        return parse(fetch(url), url)
    except (PageError, nzfetch.UnexpectedReply) as exc:
        if getattr(exc, "limited", False):
            raise
        time.sleep(1)
        return parse(fetch(url), url)


def plain(text):
    """Text for comparing only: case, macrons, quotes, dashes and spacing do not matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036]", "", str(text or ""))
    text = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^a-z0-9$.]+", " ", text.casefold()).split())
