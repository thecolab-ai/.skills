#!/usr/bin/env python3
"""Read the published findings of NZ On Air's audience surveys, edition by edition."""
from __future__ import annotations

import re
import sys
from urllib.parse import urljoin

import webpage
from webpage import InputError, Node, Parser, get_tree, matches, plain, query_text, skips, visible_date

LISTING = "https://www.nzonair.govt.nz/news/?type=research"
HOSTS = {"www.nzonair.govt.nz"}
PUBLISHER = "NZ On Air"
LICENCE = ("© NZ On Air. Free accurate reproduction with credit to NZ On Air: "
           "https://www.nzonair.govt.nz/copyright-and-terms-use/")
MAX_PAGES = 30  # 10 pages on 30 December 2026
SURVEY = re.compile(r"where are the .*audiences|media use\b")
GENERAL = re.compile(r"where are the audiences (\d{4})")
METHOD = re.compile(r"margin of error|sample size|survey of [\w ]*[\d,]{3}|surveyed [\d,]{3}|asked [\d,]{3}|more than [\d,]+ children"
                    r"|\d+ households|interviews? with|respondents aged|people aged|aged \d+ ?\+|aged \d+ plus|focus groups", re.I)
COMPARE = ("Survey years differ in sample, method and question wording, and children's and group surveys cover other "
           "people. Quote the edition with each figure and do not mix them.")


def own_text(node: Node) -> str:
    """The words of a bullet without those of the bullets nested in it."""
    copy = Node(node.tag, node.attrs)
    copy.children = [c for c in node.children if isinstance(c, str) or c.tag not in ("ul", "ol")]
    return copy.text()


def editions_on(page: Node) -> tuple[list[dict], list[str], int, int]:
    main = page.one("main")
    shown = re.fullmatch(r"Page (\d+) of (\d+)", main.one("p", "pagination__info").text())
    tiles = main.all("div", "tile")
    if not shown or not tiles:
        raise ValueError("no research listing")
    rows, skipped = [], []
    for index, tile in enumerate(tiles, 1):
        try:
            anchor = tile.one("a", "tile__link")
            if not anchor.text() or not anchor["href"].strip():
                raise ValueError("missing title or article link")
        except ValueError as exc:
            skipped.append(f"page {shown[1]}, card {index}: {tile.text()[:100]} ({exc})")
            continue
        title = plain(anchor.text())
        if not SURVEY.search(title):
            continue
        try:  # the datetime attribute is the same wrong day on every card
            published = visible_date(tile.one("time", "tile__date").text())
        except ValueError as exc:
            skipped.append(f"{anchor.text()} ({exc})")
            continue
        year = re.search(r"\b(20\d\d)\b", title)
        group = ("general" if GENERAL.match(title) and GENERAL.match(title)[0] == title
                 else "children" if "children" in title else "other group")
        rows.append({"title": anchor.text(), "year": int(year[1]) if year else int(published[:4]),
                     "group": group, "published": published, "url": urljoin(LISTING, anchor["href"])})
    return rows, skipped, int(shown[1]), int(shown[2])


def listing(args, enough=lambda rows: False) -> tuple[list[dict], list[str], str]:
    rows, skipped, number, pages = [], [], 1, 1
    while number <= pages and not enough(rows):
        url = f"{LISTING}&p={number}"
        args.asked["url"] = url
        page, when = get_tree(url, HOSTS)
        found, bad, current, pages = editions_on(page)
        if current != number or pages > MAX_PAGES:
            raise ValueError(f"asked for listing page {number}, got {current} of {pages}")
        rows += found
        skipped += bad
        number += 1
    return rows, skipped, when


def editions(args):
    rows, skipped, when = listing(args)
    if not rows:
        raise ValueError("no audience surveys in the research listing")
    return rows, {"source_url": LISTING, "retrieved_at": when, "returned": len(rows),
                  "latest_data": max(r["published"] for r in rows), **skips(skipped)}


def choose(args) -> tuple[dict, list[str]]:
    """The edition asked for, or the newest survey of the general population."""
    if not args.edition:
        rows, skipped, _ = listing(args, lambda rows: any(r["group"] == "general" for r in rows))
        rows = [r for r in rows if r["group"] == "general"]
        if not rows:
            raise ValueError("no general survey in the research listing")
        return max(rows, key=lambda r: r["published"]), skipped
    rows, skipped, _ = listing(args)
    found = [r for r in rows if matches(args.edition, r["title"], str(r["year"]))]
    if len(found) > 1:  # a bare year means the general survey of that year
        general = [r for r in found if r["group"] == "general"]
        found = general if len(general) == 1 and re.fullmatch(r"\d{4}", args.edition) else found
    if len(found) != 1:
        problem = "matches several editions" if found else "matches no edition"
        if skipped and not found:
            problem += f" ({len(skipped)} could not be read: {'; '.join(skipped)})"
        raise InputError(f"{args.edition!r} {problem}. Choose from: {'; '.join(r['title'] for r in found or rows)}")
    return found[0], skipped


def passages(main: Node) -> list[dict]:
    """The article's own words in page order, with the heading and the parent bullet they sit under."""
    rows, section, bodies = [], None, main.all("div", "rich-text")
    inside = {id(n) for body in bodies for n in body.walk()}
    for node in main.walk():
        if node.tag in ("h2", "h3", "h4", "summary"):
            section = node.text() or section
            section = None if section == "Skip to" else section
        elif id(node) in inside and node.tag in ("p", "li"):
            parent = node.parent.parent if node.tag == "li" and node.parent.parent else None
            if node.tag == "p" and node.parent.tag == "li":
                continue
            if text := own_text(node):
                under = own_text(parent) if parent and parent.tag == "li" else None
                rows.append({"section": section, "under": under, "text": text})
    return rows


def documents(main: Node) -> list[dict]:
    rows = []
    for anchor in main.all("a", "document__link"):
        label = " ".join(c if isinstance(c, str) else c.text() for c in anchor.children
                         if isinstance(c, str) or "sr-only" not in c["class"])
        box = anchor.parent
        while box.parent and not box.all("p", "document__meta"):
            box = box.parent
        size = box.all("p", "document__meta")
        rows.append({"title": " ".join(label.split()), "url": urljoin(LISTING, anchor["href"]),
                     "size": size[0].text() if len(size) == 1 else None})
    return rows


def findings(args):
    edition, skipped = choose(args)
    args.asked["url"] = edition["url"]
    page, when = get_tree(edition["url"], HOSTS)
    main = page.one("main")
    published = visible_date(main.one("time", "standard-hero__date").text())
    if plain(main.one("h1").text()) != plain(edition["title"]):
        raise ValueError("the article is not the one listed")
    rows, files = passages(main), documents(main)
    if not rows:
        raise ValueError("the article has no text")
    method = [r["text"] for r in rows if METHOD.search(r["text"])]
    if args.search:
        rows = [r for r in rows if matches(args.search, r["text"], r["under"])]
    facts = {"source_url": edition["url"], "retrieved_at": when, "latest_data": published,
             "edition": edition["title"], "year": edition["year"], "group": edition["group"], "published": published,
             "returned": len(rows), "survey_method": method, "documents": files, "warnings": [COMPARE]}
    if edition["group"] != "general":
        facts["warnings"].insert(0, f"This is a {edition['group']} survey, not the survey of the whole population.")
    if skipped:
        facts["warnings"].append(f"These research cards could not be read and were not considered: {'; '.join(skipped)}")
    if not rows:
        facts["note"] = ("This article does not mention that. The full report may (see the documents), or an older edition. "
                         "Absence here is not a zero.")
    return rows, facts


def build() -> Parser:
    parser = Parser(prog="cli.py", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    text = "every audience survey published, newest first"
    command = sub.add_parser("editions", help=text, description=text)
    command.set_defaults(lookup=editions)
    command.add_argument("--json", action="store_true", help="machine-readable output")
    text = "what one edition found, in NZ On Air's words"
    command = sub.add_parser("findings", help=text, description=text)
    command.set_defaults(lookup=findings)
    command.add_argument("edition", nargs="?", type=query_text,
                         help="a year or words from the title, for example 2024 or \"children 2025\". Newest general survey if left out")
    command.add_argument("--search", type=query_text, help="only findings with these words, for example Spotify")
    command.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def show(rows: list[dict], meta: dict):
    if "edition" not in meta:
        for row in rows:
            yield f"{row['published']}  {row['title']}  [{row['group']}]\n    {row['url']}"
        return
    yield f"{meta['edition']} ({meta['group']} survey, published {meta['published']})"
    if "note" in meta:
        yield meta["note"]
    section = None
    for row in rows:
        if row["section"] != section:
            section = row["section"]
            yield f"\n{section}"
        yield f"- {row['under'] + ' > ' if row['under'] else ''}{row['text']}"
    if meta["survey_method"]:
        yield "\nHow it was measured:"
        yield from (f"- {text}" for text in meta["survey_method"])
    if meta["documents"]:
        yield "\nReports:"
        yield from (f"- {d['title']} ({d['size'] or 'size not stated'}): {d['url']}" for d in meta["documents"])


def main(argv: list[str] | None = None) -> int:
    return webpage.run(sys.argv[1:] if argv is None else argv, build, show,
                       source=LISTING, publisher=PUBLISHER, licence=LICENCE)


if __name__ == "__main__":
    raise SystemExit(main())
