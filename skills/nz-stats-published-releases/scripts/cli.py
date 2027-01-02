#!/usr/bin/env python3
"""News stories and statistical releases that Stats NZ has already published, by date and topic."""
from __future__ import annotations

import argparse
import re
import sys
import urllib.parse
from datetime import date, datetime, timedelta
from typing import Any

from statsnz import (
    ORIGIN, ArgumentParser, Page, SourceError, choose, clean, fold, load_page, meta_for, nz_time, positive, result_envelope, run,
)
import nztime

LIST_URL = ORIGIN + "/news/"
KINDS = {"news": 138, "release": 139, "experimental": 493, "indicator": 1625, "report": 385}
FOLDERS = {"news": "news", "information-releases": "release", "experimental": "experimental", "indicators": "indicator", "reports": "report"}
PAGE = 12
CONTACT = re.compile(r"enquir|contact|ISSN|subscribe", re.I)


def iso_day(text: str) -> date:
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError as exc:
        raise argparse.ArgumentTypeError("use a real date as YYYY-MM-DD") from exc


def list_url(kinds: list[str], topics: list[int], start: int) -> str:
    url = f"{LIST_URL}?categoryFiltersID={','.join(str(KINDS[k]) for k in kinds)}"
    if topics:
        url += f"&topicFiltersID={','.join(map(str, topics))}"
    return url + (f"&start={start}" if start else "")


def topic_ids(page: Page) -> dict[str, int]:
    terms = ((page.data.get("FilterTerms") or {}).get("128") or {}).get("Children") or []
    out = {clean(t.get("DisplayName")): t["ID"] for t in terms if t.get("DisplayName") and isinstance(t.get("ID"), int)}
    if len(out) < 20:
        raise SourceError(6, "Stats NZ no longer lists its topics on this page; its layout has changed", page.url)
    return out


def entries(page: Page, skipped: list[str]) -> list[dict[str, Any]]:
    out = []
    for raw in page.data.get("PaginatedBlockPages") or []:
        if not isinstance(raw, dict):
            skipped.append("malformed list entry")
            continue
        title, when, link = clean(raw.get("Title")), nz_time(raw.get("PageDate")), raw.get("PageLink")
        if not (title and when and link):
            skipped.append(title or str(link) or "an entry with no title")
            continue
        url = urllib.parse.urljoin(ORIGIN, link)
        folder = urllib.parse.urlsplit(url).path.strip("/").split("/")[0]
        out.append({"title": title, "kind": FOLDERS.get(folder, folder), "published": when,
                    "summary": clean(raw.get("MetaDescription")) or clean(raw.get("FeaturedText")) or None, "url": url})
    return out


def published(args: argparse.Namespace) -> dict[str, Any]:
    today = nztime.now().date()
    if args.days and (args.start or args.end):
        raise SourceError(2, "use --days, or --from and --to, not both", LIST_URL)
    if args.end and not args.start:
        raise SourceError(2, "--to needs --from", LIST_URL)
    end = args.end or today
    start = args.start or today - timedelta(days=args.days or 7)
    if start > end or start > today:
        raise SourceError(2, "the window must start on or before its end, and not in the future", LIST_URL)
    kinds = list(dict.fromkeys(args.kind or ["news", "release"]))
    names: list[str] = []
    ids: list[int] = []
    if args.topic:
        known = topic_ids(load_page(LIST_URL))
        names = list(dict.fromkeys(n for wanted in args.topic for n in choose(wanted, known, "topic", LIST_URL)))
        ids = [known[n] for n in names]
    skipped: list[str] = []
    seen: dict[str, dict[str, Any]] = {}
    warnings: list[str] = []
    first = list_url(kinds, ids, 0)
    oldest, reached, page = None, False, None

    def one(index: int) -> tuple[Page, list[date]]:
        """One page of the list, checked to be the page asked for, with its entries kept in *seen*."""
        got = load_page(list_url(kinds, ids, index * PAGE))
        paging = got.data.get("Pagination")
        if index == 0 and not isinstance(paging, dict) and got.data.get("PaginatedBlockPages") == [] and ids:
            return got, []  # the topic has no entries of this kind
        if not isinstance(paging, dict) or not isinstance(paging.get("totalPages"), int):
            raise SourceError(6, "Stats NZ list has no paging details; its layout has changed", got.url)
        if paging.get("pageStart") != index * PAGE:
            raise SourceError(6, "Stats NZ answered with a different page of the list", got.url)
        if paging["totalPages"] <= index or paging.get("notLastPage") != (index + 1 < paging["totalPages"]):
            raise SourceError(6, "Stats NZ list has inconsistent paging details", got.url)
        odd: list[str] = []
        found = entries(got, odd)
        if not found:
            raise SourceError(6, "Stats NZ list page has no readable entries; its layout has changed", got.url)
        skipped.extend(x for x in odd if x not in skipped)
        for row in found:
            seen.setdefault(row["url"], row)
        days = [datetime.fromisoformat(r["published"]).date() for r in found]
        if days != sorted(days, reverse=True):
            warnings.append(f"Page {index + 1} of the list is not in date order, so an entry may be missing.")
        return got, days

    page, days = one(0)
    index = 0
    if days and days[-1] > end:  # an old window: halve the list until the page that holds its newest day
        low, high = 1, page.data["Pagination"]["totalPages"] - 1
        while low < high:
            middle = (low + high) // 2
            if one(middle)[1][-1] > end:
                low = middle + 1
            else:
                high = middle
        index = min(low, page.data["Pagination"]["totalPages"] - 1)
        page, days = one(index)
    for turn in range(1, args.max_pages + 1):
        if not days:
            reached = True
            break
        oldest, paging = min(days), page.data["Pagination"]
        if days[-1] < start:
            reached = True
            break
        if index + 1 >= paging["totalPages"] or not paging.get("notLastPage"):
            reached = paging["totalPages"] < 100
            if not reached:
                warnings.append(f"Stats NZ lists only its newest 1,200 entries, back to {oldest}. Anything older in this window is missing.")
            break
        if turn == args.max_pages:
            warnings.append(f"Stopped after {args.max_pages} pages, at {oldest}. Anything older in this window is missing. Raise --max-pages or shorten the window.")
            break
        index += 1
        page, days = one(index)
    window = [r for r in seen.values() if start <= datetime.fromisoformat(r["published"]).date() <= end]
    before = [r for r in seen.values() if datetime.fromisoformat(r["published"]).date() <= end]
    newest = None
    if before:
        top = max(before, key=lambda r: r["published"])
        newest = {k: top[k] for k in ("title", "published", "url")}
    words = fold(args.match or "").split()
    if args.match is not None and not words:
        raise SourceError(2, "supply at least one word to match", LIST_URL)
    rows = [r for r in window if all(re.search(rf"(?:^| ){re.escape(w)}", fold(f"{r['title']} {r['summary'] or ''}")) for w in words)]
    rows.sort(key=lambda r: r["published"], reverse=True)
    complete = reached and not any("not in date order" in w for w in warnings)
    return result_envelope(rows, meta_for(
        first, page.retrieved_at, max((r["published"] for r in seen.values()), default=None), skipped=skipped, complete=complete,
        window={"from": start.isoformat(), "to": end.isoformat(), "time_zone": "Pacific/Auckland"}, kinds=kinds, topics=names or None,
        entries_in_window=len(window), newest_listed=newest, warnings=warnings))


def lines(content: str) -> list[tuple[str, str]]:
    """(kind, text) for each heading, paragraph, list item and table row."""
    def flat(found: re.Match[str]) -> str:
        cells = [clean(c) for c in re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", found.group(1), re.S | re.I)]
        return f"<p>{' | '.join(cells)}</p>" if any(cells) else ""
    text = re.sub(r"<tr\b[^>]*>(.*?)</tr>", flat, content, flags=re.S | re.I)
    text = re.sub(r"</?(?:span|strong|em|b|i|sup|sub)\b[^>]*>", "", text)
    out, tag = [], "p"
    for part in re.split(r"(</?(?:p|h[1-6]|li|ul|ol|table|tbody|thead|div|br)\b[^>]*>)", text, flags=re.I):
        opened = re.match(r"<(\w+)", part)
        if re.match(r"</?(?:p|h[1-6]|li|ul|ol|table|tbody|thead|div|br)\b", part, re.I):
            tag = opened.group(1).lower() if opened else tag
        else:
            said = clean(part)
            if said:
                out.append(("heading" if re.fullmatch(r"h[1-6]", tag) else "text", re.sub(r"\s+([,;:]|\.(?!\.))", r"\1", said)))
    return out


def read(args: argparse.Namespace) -> dict[str, Any]:
    parts = urllib.parse.urlsplit(urllib.parse.urljoin(ORIGIN, args.page))
    folder = parts.path.strip("/").split("/")[0]
    if parts.scheme != "https" or parts.netloc != "www.stats.govt.nz" or folder not in FOLDERS or parts.path.count("/") < 2 or not parts.path.strip("/").count("/"):
        raise SourceError(2, "give the url of one story or release from the published command", LIST_URL)
    url = f"{ORIGIN}{parts.path.rstrip('/')}/"
    page = load_page(url)
    sections: list[dict[str, Any]] = [{"heading": None, "text": []}]
    for block in page.blocks:
        if block.get("ClassName") != "TextBlock" or CONTACT.search(clean(block.get("Title"))):
            continue
        keep = True
        for kind, said in lines(block.get("Content") or ""):
            if kind == "heading":
                keep = not CONTACT.search(said)
                if keep:
                    sections.append({"heading": said, "text": []})
            elif keep:
                sections[-1]["text"].append(said)
    sections = [s for s in sections if s["text"]]
    if not sections:
        raise SourceError(6, "this Stats NZ page has no readable text blocks; open the link instead", url)
    charts = [clean(b.get("GraphHeading") or b.get("Title")) for b in page.blocks if b.get("ClassName") == "GraphTableBlock"]
    row = {"title": page.title, "kind": FOLDERS[folder], "published": page.published, "url": url, "sections": sections,
           "downloads": [{"title": t, "url": u} for t, u in page.documents()], "charts_not_shown": charts, "next_release": page.next_release()}
    return result_envelope([row], meta_for(url, page.retrieved_at, page.published, complete=not charts, warnings=[
        f"Charts on this page are not shown ({len(charts)}). See the page for them."] if charts else []))


def topics(args: argparse.Namespace) -> dict[str, Any]:
    page = load_page(LIST_URL)
    rows = [{"topic": name} for name in sorted(topic_ids(page), key=fold)]
    newest = page.data.get("PaginatedBlockPages") or [{}]
    return result_envelope(rows, meta_for(LIST_URL, page.retrieved_at, nz_time(newest[0].get("PageDate")), complete=True))


def show(args: argparse.Namespace, payload: dict[str, Any]):
    meta = payload["meta"]
    for r in payload["results"]:
        if args.command == "topics":
            yield r["topic"]
        elif args.command == "published":
            yield f"{r['published'][:16].replace('T', ' ')} [{r['kind']}] {r['title']}"
            if r["summary"]:
                yield f"  {r['summary']}"
            yield f"  {r['url']}"
        else:
            yield f"{r['title']} (published {(r['published'] or 'date not stated')[:16].replace('T', ' ')})"
            for section in r["sections"]:
                if section["heading"]:
                    yield f"## {section['heading']}"
                yield from section["text"]
            for doc in r["downloads"]:
                yield f"Download: {doc['title']}: {doc['url']}"
            if r["next_release"]:
                yield f"Next release: {r['next_release']}"
    if args.command == "published":
        window = meta["window"]
        yield f"Window: {window['from']} to {window['to']}, New Zealand dates. {len(payload['results'])} shown of {meta['entries_in_window']} in the window."
        if not payload["results"] and meta.get("newest_listed"):
            yield f"Newest before the window ended: {meta['newest_listed']['title']} ({meta['newest_listed']['published'][:10]})"


def build() -> argparse.ArgumentParser:
    parser = ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    listing = sub.add_parser("published", help="what came out in a date window")
    listing.add_argument("--days", type=positive, help="how many days back from today (default 7)")
    listing.add_argument("--from", dest="start", type=iso_day, metavar="YYYY-MM-DD")
    listing.add_argument("--to", dest="end", type=iso_day, metavar="YYYY-MM-DD")
    listing.add_argument("--kind", action="append", choices=list(KINDS), help="repeatable; default news and release")
    listing.add_argument("--topic", action="append", help="a Stats NZ topic, repeatable")
    listing.add_argument("--match", help="words in the title or summary")
    listing.add_argument("--max-pages", type=positive, default=6, help="list pages of 12 to read, about 10 seconds each (default 6)")
    listing.set_defaults(run=published)
    one = sub.add_parser("read", help="text, downloads and next release date of one page")
    one.add_argument("page", help="url from the published command")
    one.set_defaults(run=read)
    names = sub.add_parser("topics", help="topic names for --topic")
    names.set_defaults(run=topics)
    for command in (listing, one, names):
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(sys.argv[1:] if argv is None else argv, build, LIST_URL, show)


if __name__ == "__main__":
    raise SystemExit(main())
