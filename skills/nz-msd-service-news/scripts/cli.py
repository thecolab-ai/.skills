#!/usr/bin/env python3
"""News and service announcements from Work and Income and StudyLink."""
from __future__ import annotations

import argparse
import re
import urllib.parse
from datetime import date, datetime, timedelta
from typing import Any

import dom
import msd
import studylink
import winews
from runtime import NZ, InputError, Parser, SourceChanged, given, nzfetch, plain, run

SITES = {"work-and-income": ("Work and Income", winews), "studylink": ("StudyLink", studylink)}
PUBLISHER = "Ministry of Social Development"
LICENCE = f"{msd.LICENCE}, the same for StudyLink ({studylink.SITE}/about-this-site/privacy-disclaimer-and-copyright-information.html)"
RECENT = timedelta(days=180)
OLD_TITLES = ("Titles stay as first published, so a notice called \"proposed\" may since have become law or been dropped. "
              "Read it with the notice command.")


def today() -> date:
    return datetime.now(NZ).date()


def merged(rows: list[dict]) -> list[dict]:
    """One record for a notice that a site lists at two addresses."""
    found: dict[tuple, dict] = {}
    for row in rows:
        kept = found.setdefault((row["site"], plain(row["title"]), row["published"]), {**row, "also_listed_at": []})
        if row["url"] != kept["url"]:
            kept["also_listed_at"].append(row["url"])
            kept["summary"] = kept["summary"] or row["summary"]
    return list(found.values())


def news(args) -> tuple[list[dict], dict]:
    since = args.since or today() - RECENT
    if since > today():
        raise InputError(f"--since {since.isoformat()} is in the future")
    rows: list[dict] = []
    skipped: list[dict] = []
    oldest: dict[str, str] = {}
    failed: list[Exception] = []
    notes: list[str] = []
    chosen = [args.site] if args.site else list(SITES)
    for key in chosen:
        label, reader = SITES[key]
        try:
            found, odd, complete = reader.listing(since)
        except (nzfetch.FetchError, ValueError) as exc:
            failed.append(exc)
            skipped.append({"record": f"all {label} news", "reason": str(exc)[:200], "source_url": reader.NEWS})
            continue
        skipped += [{"site": label, **bad} for bad in odd]
        oldest[label] = min(row["published"] for row in found)
        if not complete:
            notes.append(f"The {label} news could not be read all the way back to {since.isoformat()}.")
        elif oldest[label] > since.isoformat():
            notes.append(f"{label} lists no notice before {oldest[label]}, so nothing can be said about earlier dates.")
        rows += [{"site": label, **row} for row in found]
    if len(failed) == len(chosen):
        raise failed[0]
    newest = max(row["published"] for row in rows)
    rows = [row for row in merged(rows) if row["published"] >= since.isoformat()]
    if args.search:
        rows = [row for row in rows if plain(args.search) in plain(f"{row['title']} {row['summary'] or ''}")]
        notes.append("Only titles and summaries were searched. Archived StudyLink notices have no summary.")
    if not rows and failed:
        raise failed[0]
    if not rows and skipped:
        gap = skipped[0]
        raise SourceChanged(f"Cannot rule out notices since {since} because {gap['site']} news is incomplete ({gap['reason']}).")
    if any("proposed" in plain(row["title"]) for row in rows):
        notes.append(OLD_TITLES)
    rows.sort(key=lambda row: (row["published"], row["title"]), reverse=True)
    return rows, {"source_url": SITES[chosen[0]][1].NEWS, "sources": [SITES[key][1].NEWS for key in chosen],
                  "latest_data": newest, "since": since.isoformat(), "oldest_read": oldest, "skipped": skipped, "notes": notes}


def holder(node: dom.Node) -> dom.Node:
    box = dom.Node("p", {})
    box.children.append(node)
    return box


def links_in(page: msd.Page) -> list[dict[str, str]]:
    """Every link in the notice, also those that stand alone between paragraphs."""
    found: dict[str, dict[str, str]] = {}
    started = False
    for node in page.main.walk():
        if node.tag == "h2" and plain(node.text()) in msd.FURNITURE:
            break
        started = started or node.tag == "h1"
        if started and node.tag == "a":
            for link in msd.web_links(holder(node), page.url):
                found.setdefault(link["url"], link)
    return list(found.values())


def notice(url: str) -> tuple[list[dict], dict]:
    parts = urllib.parse.urlsplit(url)
    for label, reader in SITES.values():
        base = urllib.parse.urlsplit(reader.NEWS)
        folder = base.path.removesuffix("/index.html") + "/"
        rest = parts.path.removeprefix(folder)
        listing = re.fullmatch(r"(?:index(?:-20\d\d)?\.html|20\d\d|)/?", rest)
        if parts.scheme == "https" and parts.netloc == base.netloc and rest != parts.path and not listing and not parts.query:
            break
    else:
        raise InputError("notice needs the url of a notice from the news command, such as " + studylink.NEWS.replace("index", "2026/title"))
    page = reader.article(urllib.parse.urlunsplit(parts._replace(fragment="")))
    sections = [{"heading": section["heading"], "text": msd.lines(section["blocks"])} for section in page.sections()]
    row = {"site": label, "title": page.title, "published": page.published.isoformat(), "page_updated": page.updated,
           "sections": sections, "links": links_in(page), "url": page.url}
    notes = [f"This notice was edited on {page.updated}, after it was published."] if page.updated > row["published"] else []
    return [row], {"source_url": page.url, "latest_data": page.updated, "notes": notes}


def answer(args) -> tuple[list[dict], dict]:
    return news(args) if args.command == "news" else notice(args.notice_url)


def show(args, results: list[dict], meta: dict[str, Any]) -> None:
    if args.command == "news":
        print(f"{len(results)} notice(s) since {meta['since']}")
        for row in results:
            print(f"\n{row['published']}  {row['site']}: {row['title']}\n  {row['url']}")
            if row["summary"]:
                print(f"  {row['summary']}")
        return
    row, = results
    print(f"{row['title']}\n{row['site']}, published {row['published']}, last edited {row['page_updated']}")
    for section in row["sections"]:
        print(f"\n{section['heading'] or ''}".rstrip())
        for line in section["text"]:
            print(f"  {line}")
    print()
    for link in row["links"]:
        print(f"Link: {link['text']} {link['url']}")


def day(value: str) -> date:
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        raise argparse.ArgumentTypeError("needs a date such as 2026-07-01") from None


def build() -> Parser:
    parser = Parser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    listed = commands.add_parser("news", help="notices from both sites, newest first", allow_abbrev=False)
    listed.add_argument("--site", choices=list(SITES), help="only one site")
    listed.add_argument("--since", type=day, help="published on or after this date (default the last 180 days)")
    listed.add_argument("--search", type=given, help="text in the title or summary")
    one = commands.add_parser("notice", help="the full text of one notice", allow_abbrev=False)
    one.add_argument("notice_url", metavar="URL", type=given, help="a url from the news command")
    for command in (listed, one):
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(build, answer, show, name="nz-msd-service-news", source_url=winews.NEWS, publisher=PUBLISHER, licence=LICENCE, argv=argv)


if __name__ == "__main__":
    raise SystemExit(main())
