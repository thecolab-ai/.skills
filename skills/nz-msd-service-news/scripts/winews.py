#!/usr/bin/env python3
"""Read the Work and Income news listing and one news article (stdlib only)."""
from __future__ import annotations

import re
import urllib.parse
from datetime import date
from typing import Any

import dom
import msd
from runtime import SourceChanged, collect, fetch, nzfetch

NEWS = msd.SITE + "/about-work-and-income/news"
MAX_PAGES = 12


def card(node: dom.Node) -> dict[str, Any]:
    links = [link for head in node.all("h2", "h3") for link in msd.web_links(head, NEWS)]
    stamps = node.all(cls="dateformat")
    if len(links) != 1 or len(stamps) != 1:
        raise ValueError("no single title and date")
    if urllib.parse.urlsplit(links[0]["url"]).hostname not in msd.HOSTS:
        raise ValueError("the article is on another website")
    summary = " ".join(p.text() for p in node.all("p"))
    return {"title": links[0]["text"], "published": msd.nz_date(stamps[0].text()).isoformat(),
            "summary": summary or None, "url": links[0]["url"]}


def listing(since: date | None = None) -> tuple[list[dict], list[dict], bool]:
    """Articles newest first, those that could not be read, and whether every page back to ``since`` was read.

    Follows the listing's own "Next" links, then its yearly archive pages, and stops once ``since`` is passed.
    A page that cannot be read, or that shows no articles, is named, and the pages it links to are still read.
    """
    rows: dict[str, dict] = {}
    skipped: list[dict] = []
    failed: list[Exception] = []
    queue, seen = [NEWS], set()
    years: set[int] = set()
    while queue and len(seen) < MAX_PAGES:
        url = queue.pop(0)
        seen.add(url)
        mains: list[dom.Node] = []
        good: list[dict] = []
        try:
            mains = dom.parse(fetch(url, msd.HOSTS)).all("main")
            cards = mains[0].all("li", cls="news-articles__article") if len(mains) == 1 else []
            if not cards:
                raise SourceChanged("the news listing has no articles in the place they are shown")
            good, bad = collect(cards, card, lambda node: node.text())
            skipped += bad
        except (nzfetch.FetchError, ValueError) as exc:
            failed.append(exc)
            skipped.append({"record": "a page of the news listing", "reason": str(exc)[:200], "source_url": url})
            if isinstance(exc, nzfetch.Blocked):  # asking again would only make it worse
                break
        years.update(int(row["published"][:4]) for row in good)
        rows.update({row["url"]: row for row in good if row["url"] not in rows})
        if since and good and min(row["published"] for row in good) < since.isoformat():
            queue = []
            break
        links = [(a, urllib.parse.urljoin(NEWS, a.attrs.get("href") or "")) for main in mains[:1] for a in main.all("a")]
        following = [to for a, to in links if (a.attrs.get("aria-label") or "").strip().lower() == "next"]
        archives = {to for _a, to in links if re.fullmatch(re.escape(NEWS) + r"/20\d\d", to)}
        queue = [to for to in following + sorted(archives | set(queue), reverse=True) if to not in seen]
        queue = list(dict.fromkeys(queue))
    if not rows:
        raise failed[0]
    if queue and not failed:
        skipped.append({"record": "a page of the news listing", "reason": "page limit reached", "source_url": queue[0]})
    # A new January item can appear before the previous year's archive is linked.
    start = since.year if since else min(years)
    for year in range(max(years) - 1, start - 1, -1):
        if year not in years:
            skipped.append({"record": f"{year} news archive", "reason": "year missing from the listing", "source_url": NEWS})
            break
    return sorted(rows.values(), key=lambda row: row["published"], reverse=True), skipped, not skipped


class Article(msd.Page):
    """A news page, with the date it was first published as well as when it was last updated."""

    def __init__(self, markup: str, url: str) -> None:
        super().__init__(markup, url)
        stamps = [t for t in self.main.all("time") if re.match(r"20\d\d-\d\d-\d\d", t.attrs.get("datetime") or "")]
        if not stamps:
            raise SourceChanged("the article no longer gives its date")
        self.published = date.fromisoformat(stamps[0].attrs["datetime"][:10])


def article(url: str) -> Article:
    return Article(fetch(url, msd.HOSTS), url)
