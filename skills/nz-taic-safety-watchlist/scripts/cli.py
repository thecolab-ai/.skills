#!/usr/bin/env python3
"""The transport safety problems on TAIC's Watchlist, and the accident inquiries behind them."""
from __future__ import annotations

import html
import re
from datetime import datetime, timedelta
from typing import Any
from urllib.parse import urljoin

import article
import runner
from runner import InputError, Parser, Source, fold, nzfetch, settle

import nztime  # runner puts lib/ on the path

ROOT = "https://taic.org.nz"
INDEX = ROOT + "/watchlist"
LICENCE = "CC BY 4.0 unless TAIC says otherwise; not for use in legal proceedings (https://taic.org.nz/copyright)"
SCOPE = "TAIC's own view of the systemic risks that concern it most. It is not a list of every risk or every accident."


def plain(markup: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", markup)).split())


def topics(src: Source) -> tuple[list[dict], str | None]:
    """The topics on the Watchlist page, and the day the list was published."""
    text = src.text(INDEX)
    cards = re.findall(r'<h3 class="card__title">\s*<a href="(/watchlist/[\w-]+)"[^>]*>(.*?)</a>(.*?)(?=<h3 class="card__title">|</section>)', text, re.S)
    rows = []
    for path, title, rest in cards:
        if "peer-organisations" in path:
            continue  # links to other countries' lists
        summary = re.search(r'<p class="card__text">(.*?)</p>', rest, re.S)
        rows.append({"topic": plain(title), "summary": plain(summary[1]) if summary else None, "url": ROOT + path})
    if not rows:
        raise ValueError("the Watchlist page has no topics")
    said = re.search(r"current Watchlist was published on (\d{1,2} [A-Z][a-z]+ \d{4})", plain(text))
    return rows, datetime.strptime(said[1], "%d %B %Y").date().isoformat() if said else None


def pick(rows: list[dict], name: str) -> dict:
    words = fold(name).split()
    found = [r for r in rows if words and all(w in fold(r["topic"] + " " + r["url"].rsplit("/", 1)[1]) for w in words)]
    exact = [r for r in found if fold(r["topic"]) == fold(name)]
    if len(exact or found) != 1:
        raise InputError(f"{name!r} matches {'more than one topic' if found else 'no topic'}. Topics: {'; '.join(r['topic'] for r in found or rows)}")
    return (exact or found)[0]


def load(src: Source, row: dict) -> dict[str, Any]:
    links = re.findall(r'href="(/sites/default/files/[^"]+\.pdf)"', src.text(row["url"]))
    if len(links) != 1:
        raise ValueError(f"the topic page links to {len(links)} articles, not one")
    pdf = urljoin(ROOT, html.unescape(links[0]))
    read = article.read(src.bytes(pdf))
    if fold(read["title"]) != fold(row["topic"]):
        raise ValueError(f"the linked article is about {read['title']!r}")
    return {**row, **read, "pdf_url": pdf}


def answer(args, src: Source) -> tuple[list[dict], dict]:
    listed, published = topics(src)
    warnings = [] if published else ["The page no longer says when this Watchlist was published."]
    if published and nztime.now().date() - datetime.fromisoformat(published).date() > timedelta(days=800):
        warnings.append(f"This Watchlist is dated {published}. TAIC makes a new one every two years, so check for a newer list.")
    if args.command == "topics":
        return listed, {**src.meta(INDEX, latest_data=published), **settle(listed, []), "scope": SCOPE, "warnings": warnings}
    number = None
    if args.command == "topic":
        chosen = [pick(listed, args.name)]
    else:
        chosen = [pick(listed, args.topic)] if args.topic else listed
        number = (args.number or "").strip().upper() or None
        if number and not re.fullmatch(article.INQUIRY, number):
            raise InputError(f"{args.number!r} is not an inquiry number: use the form RO-2023-104")
    read, skipped, cause = [], [], None
    for row in chosen:
        try:
            item = load(src, row)
            if published and item["edition"] != int(published[:4]):
                raise ValueError(f"article edition {item['edition']} differs from Watchlist published {published}")
            read.append(item)
        except nzfetch.Blocked:
            raise
        except (nzfetch.FetchError, ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
            cause = cause or exc
            skipped.append(f"{row['topic']}: {exc}")
    if not read:
        raise cause or ValueError("no article could be read")
    odd = [f"{i['inquiry']} is followed by a link labelled {i['link_label']}" for r in read for i in r["inquiries"] if "link_label" in i and number in (None, i["inquiry"], i["link_label"])]
    if odd:
        warnings.append(f"As printed by TAIC: {'; '.join(odd)}.")
    if args.command == "topic":
        rows = read
    else:
        rows = [{**i, "topic": r["topic"], "url": r["url"], "pdf_url": r["pdf_url"]} for r in read for i in r["inquiries"] if number in (None, i["inquiry"])]
        if number and not rows and not odd:
            warnings.append(f"{number} is not cited in the articles read. The Watchlist cites only some inquiries.")
    if any(i["recommendation_text"] for i in ([i for r in rows for i in r["inquiries"]] if args.command == "topic" else rows)):
        warnings.append("The state of each recommendation is as the article gave it. Where one line covers several, the order may not match the numbers.")
    meta = src.meta(rows[0]["url"] if len(chosen) == 1 and rows else INDEX, latest_data=published)
    return rows, {**meta, **settle(rows, skipped, cause if not rows and skipped else None), "scope": SCOPE, "warnings": warnings}


def show(args, rows: list[dict], meta: dict) -> None:
    def inquiry(item: dict, lead: str) -> None:
        print(f"{lead}{item['inquiry']}: {item['title']}")
        for text in item["recommendation_text"]:
            print(f"{lead}  {text}")

    if args.command == "inquiries":
        for topic in dict.fromkeys(r["topic"] for r in rows):
            print(topic)
            for row in rows:
                if row["topic"] == topic:
                    inquiry(row, "  ")
        if not rows:
            print("No matching inquiry reference.")
    for row in rows if args.command != "inquiries" else []:
        print(row["topic"])
        if args.command == "topics":
            print(f"  {row['summary'] or 'No summary given'}\n  {row['url']}")
            continue
        print(f"Problem: {row['problem']}\nSolution: {row['solution']}\n{row['first_listed']}\nInquiries cited:")
        for item in row["inquiries"]:
            inquiry(item, "  ")
        print(row["pdf_url"])
    print(f"Note: {SCOPE}")


def build() -> Parser:
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    listing = sub.add_parser("topics", help="what is on the current Watchlist")
    one = sub.add_parser("topic", help="one topic in full")
    one.add_argument("name", help="words from its title, for example boating")
    cited = sub.add_parser("inquiries", help="the inquiries cited, or the topics that cite one")
    cited.add_argument("number", nargs="?", help="for example RO-2022-102 (default all)")
    cited.add_argument("--topic", metavar="NAME", help="only this topic")
    for command in (listing, one, cited):
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def main(argv: list[str] | None = None) -> int:
    source = Source(INDEX, "Transport Accident Investigation Commission", LICENCE, {"taic.org.nz"})
    return runner.run(build(), source, answer, show, argv)


if __name__ == "__main__":
    raise SystemExit(main())
