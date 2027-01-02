"""Read published page markup: whole pages only, clean text, and tables with merged cells laid out."""
from __future__ import annotations

import re

from answer import need
import empty_page

BLOCKS = frozenset("address article aside blockquote br dd div dl dt fieldset figure footer form h1 h2 h3 h4 h5 h6 header hr li "
                   "main nav ol p pre section table tbody td tfoot th thead tr ul".split())
SILENT = frozenset("script style svg noscript template button select textarea title head".split())
# Joined letters and invisible characters that the page editor leaves in the text.
CLEAN = {"\ufb00": "ff", "\ufb01": "fi", "\ufb02": "fl", "\ufb03": "ffi", "\ufb04": "ffl", "\u200b": "", "\u200c": "", "\u200d": "",
         "\u2060": "", "\ufeff": "", "\u00ad": ""}
CLEAN_CODES = str.maketrans(CLEAN)


def read(markup, *, title=None, whole=True):
    """The parsed page. A page that is cut off, or is not the one expected, is an error."""
    found = empty_page.read(markup)
    need(found.ended or not whole, "the page is incomplete")
    if title is not None:
        titles = [text(node) for node in found.find("h1")]
        need(any(title.casefold() in one.casefold() for one in titles), f"the page is not headed {title!r}")
    return found


def blocks(node):
    """The text of an element, one entry for each paragraph, list item, heading or line."""
    done, now = [], []

    def cut():
        line = " ".join("".join(now).translate(CLEAN_CODES).split())
        if line:
            done.append(line)
        now.clear()

    def walk(one):
        for child in one.children:
            if isinstance(child, str):
                now.append(child)
            elif child.tag not in SILENT:
                block = child.tag in BLOCKS
                if block:
                    cut()
                walk(child)
                if block:
                    cut()
    walk(node)
    cut()
    return done


def text(node):
    return " ".join(blocks(node))


def inside(node, *, tag=None, cls=None):
    """Every element below this one with that tag and class, in page order."""
    return [one for one in node.walk() if one is not node and (tag is None or one.tag == tag) and (cls is None or cls in one.classes())]


def one(nodes, what):
    need(len(nodes) == 1, f"expected one {what}, found {len(nodes)}")
    return nodes[0]


def table(node):
    """Rows of cells. A merged cell is repeated in every row and column it covers, as the same element."""
    rows, held = [], {}
    for line in [row for row in inside(node, tag="tr") if next(up for up in row.up() if up.tag == "table") is node]:
        cells, column = [], 0
        waiting = [cell for cell in line.children if not isinstance(cell, str) and cell.tag in ("td", "th")]
        while waiting or column in held:
            if column in held:
                cell, left = held.pop(column)
                if left > 1:
                    held[column] = (cell, left - 1)
                cells.append(cell)
                column += 1
                continue
            cell = waiting.pop(0)
            wide, deep = (int(size) if re.fullmatch(r"[1-9][0-9]?", size) else 1 for size in (cell.get("colspan"), cell.get("rowspan")))
            for _ in range(wide):
                need(column not in held, "table cells overlap")
                cells.append(cell)
                if deep > 1:
                    held[column] = (cell, deep - 1)
                column += 1
        rows.append(cells)
    return rows
