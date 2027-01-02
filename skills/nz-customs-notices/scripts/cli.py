#!/usr/bin/env python3
"""New Zealand Customs important notices and media releases, including announced seizures."""
from __future__ import annotations

import argparse
import re
from datetime import datetime
from urllib.parse import urlsplit

import customs

NEWS = customs.SITE + "/about-us/news/"
NOTICES = NEWS + "important-notices"
ARCHIVE = NEWS + "important-notices-archive"
MEDIA = NEWS + "media-releases"
FIRST_YEAR = 2016
# 113 older releases were loaded onto this website together and all carry that day's date.
LOADED = "2020-02-05"
LOADED_NOTE = "5 February 2020 is the day Customs loaded its older releases onto this website, not the day they were issued."
ITEM = re.compile(r"/about-us/news/(important-notices-archive/important-notices-archive-\d{4}|important-notices|media-releases)/[A-Za-z0-9._~%-]+/?")


def year(value: str) -> int:
    if not re.fullmatch(r"\d{4}", value) or int(value) < FIRST_YEAR:
        raise argparse.ArgumentTypeError(f"must be a year from {FIRST_YEAR}")
    return int(value)


def archive(wanted: int, notes: list[str]) -> tuple[list[dict], dict]:
    """One archived year. Its page is a plain list of links, without dates."""
    url = f"{ARCHIVE}/important-notices-archive-{wanted}"
    page = customs.page(url, f"Important notices - {wanted}")
    items = []
    for node in page.find("a"):
        address = customs.urljoin(url, node.get("href"))
        if not address.startswith(url + "/"):
            continue
        title = " ".join(customs.text_of(n) for n in node.walk() if n.tag == "span")
        summary = " ".join(customs.text_of(n) for n in node.walk() if n.tag == "p")
        items.append({"id": None, "title": title or customs.text_of(node), "summary": summary or None,
                      "published": None, "published_year": wanted, "url": address})
    skipped = sum(not item["title"] for item in items)
    if skipped:
        notes.append(f"{skipped} archived notice(s) had no readable title and were left out.")
        items = [item for item in items if item["title"]]
    if not items:
        error = customs.Changed(f"the {wanted} archive page lists no notices, or some without a title")
        error.url = url
        raise error
    notes.append("Archived notices are listed by year only, and most print no publication date.")
    return items, {"source_url": url, "published_items": len(items) + skipped, "skipped": skipped, "partial": bool(skipped),
                   "latest_data": str(wanted), "notes": notes}


def choose(args, found: tuple[list[dict], dict], channel: str, notes: list[str]):
    items, facts = found
    rows = customs.between(items, args.since, args.until)
    if (args.since or args.until) and any(not item["published"] for item in items):
        facts["partial"] = True
        notes.append("Items without dates could not be checked against the date filter.")
    if args.words:
        query = " ".join(args.words)
        rows = [r for r in rows if customs.has_words(query, f"{r['title']} {r['summary'] or ''}")]
        notes.append("Only titles and summaries were searched, not the full text.")
    rows = sorted(({**row, "channel": channel} for row in rows), key=lambda row: row["published"] or "", reverse=True)
    if any(row["published"] == LOADED for row in rows):
        notes.append(LOADED_NOTE)
    if items and not rows and not facts["partial"]:
        notes.append("Nothing in this channel matches. That does not show that nothing happened or changed.")
    return customs.capped(rows, args.limit, facts), facts


def notices(args):
    now, notes = customs.nz_now().year, []
    if args.year and args.year > now:
        raise customs.InputError(f"--year {args.year} is in the future")
    if args.year is None:
        rows, facts = choose(args, customs.listing(NOTICES, "Important notices", notes), "important notice", notes)
        if not facts["published_items"]:
            notes.append("Customs' current notices page is empty, which happens when a new year starts. Use --year for earlier ones.")
        elif not rows or any(when and when.year < now for when in (args.since, args.until)):
            notes.append("This page holds the current notices only. Use --year for each earlier year.")
        return rows, facts
    if args.since or args.until:
        raise customs.InputError("archived notices are listed by year only: use --year without --since or --until")
    try:
        return choose(args, archive(args.year, notes), "important notice", notes)
    except customs.nzfetch.FetchError as exc:
        if exc.status == 404 and args.year >= now - 1:
            raise customs.InputError(f"{args.year} has no archive page. Leave out --year to check the current notices") from exc
        raise


def media(args):
    notes: list[str] = []
    found = customs.listing(MEDIA, "Media releases", notes)
    if not found[0]:
        raise customs.Changed("the media release list came back empty")
    return choose(args, found, "media release", notes)


def read(args):
    parts = urlsplit(args.address if "://" in args.address else customs.SITE + "/" + args.address.lstrip("/"))
    if parts.scheme != "https" or parts.netloc.lower() not in customs.HOSTS or not ITEM.fullmatch(parts.path):
        raise customs.InputError("give the address of one Customs notice or media release, as the lists print it")
    url = customs.SITE + parts.path.rstrip("/")
    try:
        page = customs.Page(customs.fetch(url).decode("utf-8", "replace"), url)
    except customs.nzfetch.FetchError as exc:
        if exc.status == 404:
            raise customs.InputError("Customs has no item at that address") from exc
        raise
    except customs.Changed as exc:
        exc.url = url
        raise
    hero = [n for n in page.find("div", "hero__content")]
    stamps = [customs.text_of(n) for box in hero for n in box.walk() if n.tag == "p"]
    printed = next((s for s in stamps if re.fullmatch(r"\d{1,2}\.\d\d[ap]m \d{1,2} [A-Z][a-z]+ \d{4}", s)), None)
    lead = [customs.written(customs.lines_of(n)) for box in hero for n in box.walk() if "hero__content__description" in n.classes()]
    # The whole main column: a notice can keep most of its text in collapsible parts, each under its label.
    blocks = [n for n in page.main.walk() if n.get("id") == "main-content"] or page.body()
    held = any(customs.lines_of(n, url) for n in page.body()) or any(customs.lines_of(n, url) for _label, n in page.accordions())
    for node in page.main.walk():
        if node.tag == "summary":
            node.tag = "h3"
    lines = [line for block in blocks for line in customs.lines_of(block, url)] if held else []
    text = "\n".join(filter(None, [*lead, customs.written(lines)]))
    if not lines:
        error = customs.Changed("the item has no text that can be read")
        error.url = url
        raise error
    links = [link for block in blocks for link in customs.links_of(block, url)]
    notes = [] if printed else ["The item prints no publication date. latest_data is when its page was last updated."]
    row = {"title": page.title, "published": None, "published_printed": printed, "url": url,
           "channel": "media release" if "/media-releases/" in url else "important notice", "text": text, "links": links}
    facts = {"source_url": url, "total": 1, "partial": False, "notes": notes, "page_updated": page.updated}
    if not printed and page.updated:
        facts["latest_data"] = page.updated[:10]
    if printed:
        row["published"] = facts["latest_data"] = datetime.strptime(printed, "%I.%M%p %d %B %Y").date().isoformat()
        if row["published"] == LOADED:
            notes.append(LOADED_NOTE)
    return [row], facts


def show(row: dict) -> str:
    if "text" in row:
        links = "".join(f"\n  {link['text']}: {link['url']}" for link in row["links"])
        return f"{row['title']}\nPublished {row['published_printed'] or 'date not stated'} ({row['channel']})\n\n{row['text']}{links}"
    return f"{row['published'] or row.get('published_year') or 'no date'}  {row['title']}\n  {row['summary'] or '(no summary)'}\n  {row['url']}"


def main(argv=None) -> int:
    parser = customs.Parser(prog="cli.py", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name, handler, about in (("notices", notices, "important notices: rule, levy, duty and form changes"),
                                 ("media", media, "media releases, including announced seizures")):
        command = sub.add_parser(name, help=about)
        command.add_argument("words", nargs="*", type=customs.words, help="words in the title or summary")
        command.add_argument("--since", type=customs.day, help="published on or after YYYY-MM-DD")
        command.add_argument("--until", type=customs.day, help="published on or before YYYY-MM-DD")
        if name == "notices":
            command.add_argument("--year", type=year, help="an archived year, from 2016")
        command.add_argument("--limit", type=customs.positive, default=25)
        command.add_argument("--json", action="store_true")
        command.set_defaults(handler=handler)
    one = sub.add_parser("read", help="the full text of one notice or release")
    one.add_argument("address", help="its address, as printed by notices or media")
    one.add_argument("--json", action="store_true")
    one.set_defaults(handler=read)
    return customs.run(argv, parser, NOTICES, show)


if __name__ == "__main__":
    raise SystemExit(main())
