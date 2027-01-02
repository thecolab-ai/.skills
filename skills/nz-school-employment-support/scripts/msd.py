#!/usr/bin/env python3
"""Read a page of the Work and Income website as headings and the text under them (stdlib only)."""
from __future__ import annotations

import re
import urllib.parse
from datetime import date, datetime
from typing import Any

import dom
from runtime import SourceChanged, fetch, plain

SITE = "https://www.workandincome.govt.nz"
HOSTS = ("www.workandincome.govt.nz",)
LICENCE = "CC BY 4.0 (https://www.workandincome.govt.nz/about-this-site/privacy-disclaimer-and-copyright-information.html)"
FURNITURE = {"share this content", "related"}


def nz_date(text: str) -> date:
    """A date such as "3 July 2026", with or without a weekday or an ordinal."""
    found = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+([A-Z][a-z]+),?\s+(20\d\d)\b", text)
    if not found:
        raise ValueError(f"no date in {text[:80]!r}")
    for style in ("%d %B %Y", "%d %b %Y"):
        try:
            return datetime.strptime(f"{found[1]} {found[2]} {found[3]}", style).date()
        except ValueError:
            continue
    raise ValueError(f"unreadable date {found[0]!r}")


class Page:
    """The blocks from the page's own heading down, without the menus above and below it."""

    def __init__(self, markup: str, url: str) -> None:
        self.url = url
        mains = dom.parse(markup).all("main")
        blocks = list(dom.blocks(mains[0])) if len(mains) == 1 else []
        self.main = mains[0] if mains else None
        starts = [i for i, (tag, _text, _node) in enumerate(blocks) if tag == "h1"]
        if len(starts) != 1:
            raise SourceChanged("the page no longer has one main heading")
        self.title = blocks[starts[0]][1]
        self.updated: str | None = None
        self.blocks: list[tuple[str, str, dom.Node]] = []
        ended = False
        for tag, text, node in blocks[starts[0] + 1:]:
            stamp = re.fullmatch(r"(?:Page last )?[Uu]pdated on (.+)", text)
            if tag == "p" and stamp:
                self.updated = nz_date(stamp[1]).isoformat()
            ended = ended or (tag == "h2" and plain(text) in FURNITURE)
            if not ended:
                self.blocks.append((tag, text, node))
        if not self.updated:
            raise SourceChanged("the page no longer says when it was updated")
        if not self.blocks:
            raise SourceChanged("the page has no content under its heading")

    def sections(self) -> list[dict[str, Any]]:
        """Each heading with its lines. Text above the first heading has heading None."""
        found: list[dict[str, Any]] = [{"heading": None, "level": 1, "blocks": []}]
        for tag, text, node in self.blocks:
            if re.fullmatch("h[2-6]", tag):
                found.append({"heading": text, "level": int(tag[1]), "blocks": []})
            else:
                found[-1]["blocks"].append((tag, text, node))
        return [s for s in found if s["heading"] or s["blocks"]]


def lines(blocks: list[tuple[str, str, dom.Node]]) -> list[str]:
    """The text of some blocks, with list items marked and table cells kept apart."""
    out = []
    for tag, text, node in blocks:
        if tag == "table":
            out += [" | ".join(row) for row in dom.rows(node)]
        elif tag == "li":
            first, *rest = node.lines()
            out += [f"- {first}", *(f"  - {line}" for line in rest)]
        else:
            out.append(text)
    return out


def web_links(node: dom.Node, base: str) -> list[dict[str, str]]:
    found = []
    for text, href in node.links():
        url = urllib.parse.urljoin(base, href)
        if url.startswith(("https://", "http://")) and not href.startswith("#") and text:
            found.append({"text": text, "url": url})
    return found


def get(path: str) -> Page:
    url = urllib.parse.urljoin(SITE, path)
    return Page(fetch(url, HOSTS), url)
