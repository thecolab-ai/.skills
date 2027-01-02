#!/usr/bin/env python3
"""Read the StudyLink news pages: the current list, the yearly archives and one notice (stdlib only)."""
from __future__ import annotations

import re
import urllib.parse
from datetime import date
from typing import Any

import dom
import msd
from runtime import SourceChanged, collect, fetch, nzfetch

SITE = "https://www.studylink.govt.nz"
HOSTS = ("www.studylink.govt.nz",)
NEWS = SITE + "/about-studylink/news/index.html"


def title(node: dom.Node) -> str:
    """The title without the "Top story" label that the first item carries inside its link."""
    label = " ".join(n.text() for n in node.all() if n.attrs.get("id") == "top-story")
    return node.text().removeprefix(label).strip()


def card(node: dom.Node) -> dict[str, Any]:
    links = [a for head in node.all(cls="title") for a in head.all("a")]
    stamps = node.all(cls="date")
    if len(links) != 1 or len(stamps) != 1 or not links[0].attrs.get("href") or not title(links[0]):
        raise ValueError("no single title and date")
    url = urllib.parse.urljoin(NEWS, links[0].attrs["href"])
    if urllib.parse.urlsplit(url).hostname not in HOSTS:
        raise ValueError("the notice is on another website")
    return {"title": title(links[0]), "published": msd.nz_date(stamps[0].text()).isoformat(),
            "summary": " ".join(p.text() for p in node.all("p")) or None, "url": url}


def listing(since: date) -> tuple[list[dict], list[dict], bool]:
    """Notices newest first, those that could not be read, and whether every page back to ``since`` was read.

    A page that cannot be read, or that shows no notices, is named, and the other pages are still read.
    """
    rows: dict[str, dict] = {}
    skipped: list[dict] = []
    failed: list[Exception] = []
    queue, seen = [NEWS], set()
    archives: set[int] = set()
    while queue:
        url = queue.pop(0)
        seen.add(url)
        mains: list[dom.Node] = []
        good: list[dict] = []
        try:
            mains = dom.parse(fetch(url, HOSTS)).all("main")
            cards = mains[0].all(cls="listing") if mains else []
            if not cards:
                raise SourceChanged("the StudyLink news page has no notices in the place they are shown")
            good, bad = collect(cards, card, lambda node: node.text())
            skipped += bad
        except (nzfetch.FetchError, ValueError) as exc:
            failed.append(exc)
            skipped.append({"record": "a page of StudyLink news", "reason": str(exc)[:200], "source_url": url})
            if isinstance(exc, nzfetch.Blocked):  # asking again would only make it worse
                break
        for row in good:
            rows.setdefault(row["url"], row)
        found = {urllib.parse.urljoin(NEWS, href) for main in mains[:1] for _text, href in main.links()}
        years = {to: int(m[1]) for to in found if (m := re.search(r"/news/index-(20\d\d)\.html$", to))}
        if url == NEWS and good and not years:
            raise SourceChanged("the StudyLink news page no longer links to its yearly archives")
        archives.update(years.values())
        queue = sorted({to for to, year in years.items() if year >= since.year and to not in seen} | set(queue), reverse=True)
    if not rows:
        raise failed[0]
    # Current notices are only a selection, even for the latest year.
    latest = max(int(row["published"][:4]) for row in rows.values())
    for year in range(latest, since.year - 1, -1):
        if year not in archives:
            skipped.append({"record": f"{year} news archive", "reason": "archive link missing", "source_url": NEWS})
            break
    return list(rows.values()), skipped, not skipped


class Article(msd.Page):
    """A StudyLink notice, read into the same parts as a Work and Income one."""

    def __init__(self, markup: str, url: str) -> None:
        self.url = url
        root = dom.parse(markup)
        mains = root.all("main")
        self.main = mains[0] if len(mains) == 1 else None
        heads = self.main.all("h1") if self.main else []
        stamps = [p for p in self.main.all("p") if p.classes == ["date"]] if self.main else []
        edited = [m.attrs.get("content") or "" for m in root.all("meta") if m.attrs.get("name") == "DC.Date.modified"]
        if len(heads) != 1 or not stamps or not edited or not re.fullmatch(r"20\d\d-\d\d-\d\d", edited[0]):
            raise SourceChanged("the notice no longer has one heading, a date and a last edited date")
        self.title, self.updated = heads[0].text(), edited[0]
        self.published = msd.nz_date(stamps[0].text())
        self.blocks = []
        found = list(dom.blocks(self.main))
        start = next(i for i, block in enumerate(found) if block[0] == "h1")
        for block in found[start + 1:]:
            if block[0] == "h2" and block[1].strip().lower() in msd.FURNITURE:
                break
            if block[2] is not stamps[0]:
                self.blocks.append(block)
        if not self.blocks:
            raise SourceChanged("the notice has no text")


def article(url: str) -> Article:
    return Article(fetch(url, HOSTS), url)
