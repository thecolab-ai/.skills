"""Read a guidance page as its own headings and wording, in order."""
from __future__ import annotations

import re

from runner import SourceChanged
import web

HEADINGS = ("h1", "h2", "h3", "h4", "h5", "h6")
FURNITURE = {"section navigation", "on this page"}


def table(page, node):
    """A table as one record per row, named by its heading row."""
    rows = [[web.text(page, cell) for cell in line.children if not isinstance(cell, str) and cell.tag in ("th", "td")] for line in web.within(node, "tr")]
    if len(rows) < 2 or not all(rows[0]) or any(len(row) != len(rows[0]) for row in rows):
        raise SourceChanged("A table on the page is laid out differently now.")
    return [dict(zip(rows[0], row)) for row in rows[1:]]


def bold_question(page, node):
    """Whether a paragraph is a question set wholly in bold, which these pages use as a heading."""
    strong = " ".join(text for part in web.within(node, "strong") if (text := web.text(page, part)))
    whole = web.text(page, node)
    return bool(whole) and whole.endswith("?") and web.fold(strong) == web.fold(whole)


def read(page, area, *, questions=False, files=None):
    """(title, sections). A section is a heading, the headings above it, its text, tables and linked files."""
    found, trail, title = [], [], None

    def begin(level, words):
        while trail and trail[-1][0] >= level:
            trail.pop()
        found.append({"heading": words, "under": [name for _, name in trail], "text": []})
        trail.append((level, words))

    for node in area.walk():
        if node is area or not page.displayed(node):
            continue
        above = [up.tag for up in list(node.up())[1:]]
        if node.tag in HEADINGS:
            words = web.text(page, node)
            if words and node.tag == "h1" and title is None:
                title, trail = words, []
                found.append({"heading": words, "under": [], "text": []})
            elif words:
                begin(int(node.tag[1]), words)
        elif "table" in above or not found:
            continue
        elif files and node.tag == "a" and re.search(files, node.get("href")):
            found[-1].setdefault("files", []).append((web.text(page, node), node.get("href")))
        elif node.tag == "table":
            found[-1].setdefault("table", []).extend(table(page, node))
        elif node.tag == "li" and not any(web.within(node, tag) for tag in HEADINGS):
            lines = page.lines(node, skip=lambda part: part.tag in ("ul", "ol", "table"))
            if lines:
                depth = sum(tag in ("ul", "ol") for tag in above) - 1
                found[-1]["text"].append("  " * max(depth, 0) + "- " + " ".join(lines))
        elif node.tag == "p" and not in_item(node):
            if questions and bold_question(page, node):
                begin(7, web.text(page, node))
            else:
                found[-1]["text"] += page.lines(node)
    if not title:
        raise SourceChanged("The page has no title where it used to be.")
    return title, [part for part in found if (part["text"] or part.get("table")) and web.fold(part["heading"]) not in FURNITURE]


def in_item(node):
    """Whether a paragraph belongs to a list entry that is read whole."""
    return any(up.tag == "li" and not any(web.within(up, tag) for tag in HEADINGS) for up in list(node.up())[1:])


def words_of(section):
    """Everything a section says, for searching."""
    cells = [str(value) for row in section.get("table", []) for value in row.values()]
    return [section["heading"], *section["text"], *cells]


def mentions(section, asked):
    """Whether any of the things asked for is in the heading or the text."""
    return any(web.matches(words, line) for words in asked for line in words_of(section))


def amounts(sections):
    """Each line or table row that states a sum of money or says "free", under its heading."""
    money = re.compile(r"\$\s?\d|: free\b", re.I)
    found = []
    for part in sections:
        found += [{"heading": part["heading"], "wording": line.strip().removeprefix("- ")} for line in part["text"] if money.search(line)]
        found += [{"heading": part["heading"], "table_row": row} for row in part.get("table", []) if any(money.search(str(cell)) for cell in row.values())]
    return found


def links(page, area, pattern):
    """Links whose address matches a pattern, with their words."""
    return [(web.text(page, link), link.get("href")) for link in web.within(area, "a") if page.displayed(link) and re.search(pattern, link.get("href"))]
