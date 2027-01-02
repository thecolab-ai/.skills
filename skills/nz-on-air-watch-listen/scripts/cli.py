#!/usr/bin/env python3
"""Find where NZ On Air says its funded shows, music and podcasts can be watched or heard."""
from __future__ import annotations

import re
import sys
from urllib.parse import parse_qs, urljoin, urlsplit

import webpage
from webpage import InputError, Node, Parser, choice, get_tree, matches, query_text, skips, visible_date

INDEX = "https://www.nzonair.govt.nz/watch-and-listen/"
HOSTS = {"www.nzonair.govt.nz"}
PUBLISHER = "NZ On Air"
LICENCE = ("© NZ On Air. Free accurate reproduction with source and copyright acknowledgement; "
           "producer photos and video excluded: https://www.nzonair.govt.nz/copyright-and-terms-use/")
MAX_PAGES = 60  # 27 pages in all on 30 December 2026
CAVEAT = ("A listing is an editorial link by NZ On Air on its listing date. It does not show that the title is "
          "still available, free, or viewable from your location.")
# Names for the hosts NZ On Air links to most. Any other host is reported without a name.
SERVICES = {
    "tvnz.co.nz": "TVNZ+", "youtube.com": "YouTube", "youtu.be": "YouTube", "threenow.co.nz": "ThreeNow",
    "rnz.co.nz": "RNZ", "maoriplus.co.nz": "Māori+", "skygo.co.nz": "Sky Go", "open.spotify.com": "Spotify",
    "thespinoff.co.nz": "The Spinoff", "nzonscreen.com": "NZ On Screen", "nzherald.co.nz": "NZ Herald",
    "stuff.co.nz": "Stuff", "tiktok.com": "TikTok", "instagram.com": "Instagram", "music.apple.com": "Apple Music",
}


def link(href: str) -> dict:
    """The published address, taken out of an Outlook Safe Links wrapper if it was pasted with one."""
    if not href.strip() or href.strip().startswith("#"):
        raise ValueError("missing destination")
    url = urljoin(INDEX, href.strip())
    parts = urlsplit(url)
    if (parts.hostname or "").endswith(".safelinks.protection.outlook.com"):
        url = parse_qs(parts.query).get("url", [""])[0]
        parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError(f"unusable link {href[:80]!r}")
    host = parts.hostname.removeprefix("www.")
    name = next((SERVICES[h] for h in SERVICES if host == h or host.endswith("." + h)), None)
    return {"service": name, "host": host, "url": url}


def title(tile: Node) -> dict:
    anchor = tile.one("a", "tile__link")
    if not anchor.text():
        raise ValueError("no title")
    # The datetime attribute is blank or the same on every card, so only the displayed date is used.
    listed = visible_date(tile.one("time", "tile__date").text())
    also = [{"label": a.text(), **link(a["href"])} for box in tile.all("div", "tile__other-links") for a in box.all("a")]
    return {"title": anchor.text(), "listed_date": listed, **link(anchor["href"]), "also_on": also}


def titles(tiles: list[Node], where: str) -> tuple[list[dict], list[str]]:
    rows, skipped = [], []
    for position, tile in enumerate(tiles, 1):
        try:
            rows.append(title(tile))
        except ValueError as exc:
            heading = " ".join(h.text() for h in tile.all("h2"))
            skipped.append(f"{where}, card {position}: {heading or 'untitled'} ({exc})")
    if not tiles:
        raise ValueError(f"no titles on {where}")
    return rows, skipped


def genres(page: Node) -> dict[str, str]:
    """Category names and addresses, from the "View all" links of the front page."""
    found = {}
    for block in page.one("main").all("div", "tiles-block"):
        slugs = {m[1] for a in block.all("a") if (m := re.search(r"(?:^|/)category/([^/?]+)/$", a["href"]))}
        if len(slugs) == 1:
            found[block.all("h2")[0].text()] = slugs.pop()
    if not found:
        raise ValueError("no categories on the front page")
    return found


def merge(rows: list[dict], more: list[dict], category: str | None) -> None:
    """Add titles, joining the categories of one that is listed in several."""
    for row in more:
        key = (row["title"], row["listed_date"], row["url"])
        same = next((r for r in rows if (r["title"], r["listed_date"], r["url"]) == key), None)
        if same is None:
            same = {**row, "categories": []}
            rows.append(same)
        if category and category not in same["categories"]:
            same["categories"].append(category)


def finish(rows: list[dict], skipped: list[str], url: str, when: str, **facts) -> tuple[list[dict], dict]:
    if skipped and not rows and "query" not in facts:
        raise ValueError(f"no readable titles, for example {skipped[0]}")
    rows.sort(key=lambda r: r["listed_date"], reverse=True)
    newest = {"latest_data": rows[0]["listed_date"]} if rows else {}
    return rows, {"source_url": url, "retrieved_at": when, **newest, "returned": len(rows), **facts,
                  **skips(skipped), "warnings": [CAVEAT]}


def front(args) -> tuple[Node, str]:
    args.asked["url"] = INDEX
    return get_tree(INDEX, HOSTS)


def latest(args):
    page, when = front(args)
    rows, skipped = [], []
    genres(page)
    for block in page.one("main").all("div", "tiles-block"):
        name = block.all("h2")[0].text()
        found, bad = titles(block.all("div", "tile"), name)
        merge(rows, found, name)
        skipped += bad
    return finish(rows, skipped, INDEX, when, coverage="front page highlights only, not the full listing")


def categories(args):
    page, when = front(args)
    rows = [{"category": name, "url": f"{INDEX}category/{slug}/"} for name, slug in genres(page).items()]
    return rows, {"source_url": INDEX, "retrieved_at": when, "returned": len(rows)}


def read_page(args, slug: str, number: int) -> tuple[list[dict], list[str], int, str, str]:
    url = f"{INDEX}category/{slug}/?p={number}"
    args.asked["url"] = url
    page, when = get_tree(url, HOSTS)
    main = page.one("main")
    info = main.one("p", "pagination__info", default=True)
    shown = re.fullmatch(r"Page (\d+) of (\d+)", info.text()) if info else None
    if info and not shown:
        raise ValueError("unreadable page count")
    current, pages = (int(shown[1]), int(shown[2])) if shown else (1, 1)
    if current != number:  # the site answers a page past the end with its last page
        raise InputError(f"page {number} does not exist, this category has {pages}")
    if pages > MAX_PAGES:
        raise ValueError(f"unexpected page count {pages}")
    rows, skipped = titles(main.all("div", "tile"), f"{slug} page {number}")
    return rows, skipped, pages, url, when


def category(args):
    if args.page < 1:
        raise InputError("--page starts at 1")
    page, _ = front(args)
    known = genres(page)
    name = choice(args.name, list(known), "category")
    found, skipped, pages, url, when = read_page(args, known[name], args.page)
    rows: list[dict] = []
    merge(rows, found, name)
    return finish(rows, skipped, url, when, category=name, page=args.page, pages=pages,
                  next_page=args.page + 1 if args.page < pages else None)


def find(args):
    page, when = front(args)
    known = genres(page)
    names = [choice(args.category, list(known), "category")] if args.category else list(known)
    rows, skipped, read = [], [], 0
    readable = 0
    for name in names:
        number = pages = 1
        while number <= pages:
            found, bad, pages, url, when = read_page(args, known[name], number)
            readable += len(found)
            merge(rows, [r for r in found if matches(args.title, r["title"])], name)
            skipped += bad
            read, number = read + 1, number + 1
    if not args.category:  # a highlight may not have reached its category page yet
        for block in page.one("main").all("div", "tiles-block"):
            found, bad = titles(block.all("div", "tile"), "front page")
            readable += len(found)
            skipped += bad
            merge(rows, [r for r in found if matches(args.title, r["title"])], None)
    if not readable:
        raise ValueError(f"no readable titles, for example {skipped[0]}")
    source = f"{INDEX}category/{known[names[0]]}/" if args.category else INDEX
    result, facts = finish(rows, skipped, source, when, query=args.title, categories_searched=names, pages_read=read)
    if not result:
        facts["note"] = "No readable title matches. NZ On Air lists a selection, so the title may still have been funded."
    return result, facts


def build() -> Parser:
    parser = Parser(prog="cli.py", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    commands = {
        "latest": (latest, "newest titles and highlights on the front page"),
        "categories": (categories, "the categories in use"),
        "category": (category, "one page of a category, newest first"),
        "find": (find, "look for a title in every category, or one"),
    }
    for name, (lookup, text) in commands.items():
        command = sub.add_parser(name, help=text, description=text)
        command.set_defaults(lookup=lookup)
        command.add_argument("--json", action="store_true", help="machine-readable output")
        if name == "category":
            command.add_argument("name", type=query_text, help="category name, for example Documentary")
            command.add_argument("--page", type=int, default=1, help="page number, from 1")
        if name == "find":
            command.add_argument("title", type=query_text, help="words from the title")
            command.add_argument("--category", type=query_text, help="search only this category, which is quicker")
    return parser


def show(rows: list[dict], meta: dict):
    if "page" in meta:
        yield f"{meta['category']}, page {meta['page']} of {meta['pages']}"
    if "coverage" in meta:
        yield f"{meta['returned']} titles: {meta['coverage']}"
    if "note" in meta:
        yield meta["note"]
    for row in rows:
        if "category" in row:
            yield f"{row['category']}: {row['url']}"
            continue
        yield f"{row['listed_date']}  {row['title']}  [{row['service'] or row['host']}]  ({', '.join(row['categories'])})"
        yield f"    {row['url']}"
        for other in row["also_on"]:
            yield f"    also on {other['label'] or other['host']}: {other['url']}"


def main(argv: list[str] | None = None) -> int:
    return webpage.run(sys.argv[1:] if argv is None else argv, build, show,
                       source=INDEX, publisher=PUBLISHER, licence=LICENCE)


if __name__ == "__main__":
    raise SystemExit(main())
