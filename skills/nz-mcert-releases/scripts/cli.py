#!/usr/bin/env python3
"""Find documents published by New Zealand's Ministry for Cities, Environment, Regions and Transport (MCERT)."""
from __future__ import annotations

import re
from urllib.parse import urljoin, urlsplit

import common
import nzfetch
from common import InputError, Parser, SourceError, Unsupported, choose, inner, iso_day, matches, plain, words

HOME = "https://www.mcert.govt.nz/publications/"
PUBLISHER = "Ministry for Cities, Environment, Regions and Transport"
LICENCE = "CC BY 4.0 unless otherwise stated"
SOURCE = common.Source(HOME, ("www.mcert.govt.nz",))
MOST_PAGES = 30


def one(node, css_class: str, *tags: str):
    """The first element inside node with this class, or None."""
    return next((item for item in node.walk() if css_class in item.classes() and (not tags or item.tag in tags)), None)


def tags_of(node) -> tuple[list[str], list[str]]:
    kinds, topics = [], []
    for anchor in inner(node, "a"):
        if "tag" in anchor.classes():
            target = anchor.get("href") or ""
            (kinds if "content-type=" in target else topics if "topic=" in target else []).append(words(anchor))
    return kinds, topics


def day_of(text: str) -> str | None:
    found = common.written_day(re.sub(r"^\s*Published:?\s*", "", text))
    return found.isoformat() if found else None


def rows(page) -> tuple[list[dict], list[dict], int, int]:
    """Documents, unreadable rows, the number of the first row and the total, for one page of the catalogue."""
    count = next((words(node) for node in page.root.walk() if "document-library-results__count" in node.classes()), "")
    shown = re.fullmatch(r"Displaying (?:([\d,]+)(?:\s*[-\u2013]\s*([\d,]+))? of )?([\d,]+) documents?", count)
    items = [node for node in page.find("li") if "document-library-row" in node.classes()]
    if not shown or (not items and shown[3] != "0"):
        raise SourceError("the catalogue has another layout than expected")
    first, last, total = (int((text or "0").replace(",", "")) for text in shown.groups())
    if first and (last or first) - first + 1 != len(items):
        raise SourceError(f"a catalogue page says {count!r} but has {len(items)} documents")
    good, bad = [], []
    for item in items:
        anchor = one(item, "document-library-row__link", "a")
        title, target = words(anchor) if anchor else "", anchor.get("href") if anchor else None
        if not title or not target:
            bad.append({"text": words(item)[:120], "reason": "no title or link"})
            continue
        date, summary = one(item, "document-library-row__date"), one(item, "document-library-row__summary")
        kinds, topics = tags_of(item)
        good.append({"title": title, "published": day_of(words(date)) if date else None, "types": kinds, "topics": topics,
                     "summary": words(summary) if summary else None, "url": urljoin(HOME, target)})
    return good, bad, first, total


def filters(page) -> tuple[list[str], list[str]]:
    """The document types and topics that the catalogue offers."""
    found: dict[str, list[str]] = {"content-type[]": [], "topic[]": []}
    names = {node.get("for"): words(node) for node in page.find("label")}
    for box in page.find("input"):
        if box.get("name") in found:
            label = names.get(box.get("id")) or next((words(up) for up in box.up() if up.tag == "label"), "")
            if label:
                found[box.get("name")].append(label)
    if not all(found.values()):
        raise SourceError("the catalogue's document types or topics were not found")
    return found["content-type[]"], found["topic[]"]


def catalogue(first_page, since: str | None) -> tuple[list[dict], dict]:
    """All documents, newest first, or those back to the day `since`."""
    documents, skipped, first, total = rows(first_page)
    if first not in (0, 1) or len(documents) + len(skipped) != min(10, total):
        raise SourceError("the first page does not match the catalogue count")
    seen, start, pages, stopped = 10, 10, 1, None
    while start < total:
        days = [item["published"] for item in documents if item["published"]]
        if since and days and min(days) < since:
            break
        if pages >= MOST_PAGES:
            stopped = f"stopped after {MOST_PAGES} pages of the catalogue"
            break
        try:
            more, bad, first, new_total = rows(SOURCE.page(f"{HOME}?start={start}"))
        except (nzfetch.FetchError, SourceError) as error:
            stopped = f"the catalogue page from document {start + 1} on could not be read: {error}"
            break
        if first != start + 1 or new_total != total or len(more) + len(bad) != min(10, total - start):
            stopped = "the catalogue changed while it was being read; ask again"
            break
        documents, skipped = documents + more, skipped + bad
        start, pages, seen = start + 10, pages + 1, seen + 10
    first_by_url = {item["url"]: item for item in reversed(documents)}
    unique = list(first_by_url.values())[::-1]
    for item in documents:
        if item is not first_by_url[item["url"]]:
            skipped.append({"text": item["title"], "reason": "duplicate link in the catalogue"})
    unread = max(0, total - seen) if stopped else 0
    if stopped:
        skipped.append({"text": f"{unread} older documents", "reason": stopped})
    return unique, {"catalogue_total": total, "documents_read": len(unique), "skipped": skipped, "partial": bool(skipped),
                    "skipped_count": len(skipped) - bool(stopped) + unread}


def listing(args) -> tuple[list[dict], dict]:
    since, until = args.since, args.until
    if since and until and since > until:
        raise InputError("--from is after --to")
    first = SOURCE.page(HOME)
    types, topics = filters(first)
    kind = choose(args.type, types, "document type") if args.type else None
    topic = choose(args.topic, topics, "topic") if args.topic else None
    documents, details = catalogue(first, since.isoformat() if since else None)
    query = " ".join(args.words)
    found, undated = [], 0
    for item in documents:
        if kind and plain(kind) not in map(plain, item["types"]) or topic and plain(topic) not in map(plain, item["topics"]):
            continue
        if query and not matches(query, item["title"], item["summary"] or "", *item["types"], *item["topics"]):
            continue
        if (since or until) and not item["published"]:
            undated += 1
            continue
        if since and item["published"] < since.isoformat() or until and item["published"] > until.isoformat():
            continue
        found.append(item)
    days = [item["published"] for item in documents if item["published"]]
    return found[:args.limit], {**details, "source_url": HOME, "latest_data": max(days, default=None), "oldest_read": min(days, default=None),
                                "words": query or None, "type": kind, "topic": topic, "matches": len(found),
                                "more_available": len(found) > args.limit, "undated_left_out": undated}


def document(url: str) -> tuple[list[dict], dict]:
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.hostname != "www.mcert.govt.nz":
        raise InputError("Give the https://www.mcert.govt.nz/publications/... address of one document, as 'list' shows it")
    if parts.path.startswith("/assets/"):
        raise Unsupported("This is the file itself. Open it in a browser; this tool reads the page that describes it")
    if not re.fullmatch(r"/publications/[^/]+/?", parts.path) or parts.query:
        raise InputError("Give the address of one document under https://www.mcert.govt.nz/publications/, as 'list' shows it")
    url = f"{HOME}{parts.path.split('/')[2]}/"
    page = SOURCE.page(url)
    title, meta, body = (one(page.root, name) for name in ("document-hero__title", "document-meta", "document-body"))
    if not title or not meta or not body:
        raise SourceError("the document page has another layout than expected")
    labels = [words(node).rstrip(":") for node in page.find("dt") if "document-card__detail-label" in node.classes()]
    values = [words(node) for node in page.find("dd") if "document-card__detail-value" in node.classes()]
    if len(labels) != len(values):
        raise SourceError("the document's details do not line up")
    details = dict(zip(labels, values))
    downloads = [urljoin(url, node.get("href")) for node in page.find("a") if "document-card__download" in node.classes() and node.get("href")]
    content, summary, date = one(body, "document-body__content"), one(body, "document-body__summary"), one(meta, "document-meta__date--published")
    text, files = [], []
    for node in content.walk() if content else []:
        if node.tag in ("p", "li", "h2", "h3", "h4", "td", "th") and not node.parent.inside("p", "li", "td", "th") and words(node):
            text.append(re.sub(r"\s*\(opens in new tab\)", "", words(node)))
        if node.tag == "a" and node.get("href"):
            files.append({"label": re.sub(r"\s*\(opens in new tab\)", "", words(node)), "url": urljoin(url, node.get("href"))})
    kinds, topics = tags_of(meta)
    day = day_of(words(date)) if date else None
    record = {"title": words(title), "published": day, "types": kinds, "topics": topics, "reference": details.get("Reference"),
              "summary": words(summary) if summary else None, "file_type": details.get("File type"), "file_size": details.get("File size"),
              "other_details": {name: value for name, value in details.items() if name not in ("Reference", "File type", "File size")},
              "download": downloads[0] if downloads else None, "contents": text, "links": files, "url": url}
    return [record], {"source_url": url, "latest_data": day}


def answer(args) -> tuple[list[dict], dict]:
    if args.command == "document":
        return document(args.url)
    if args.command == "filters":
        types, topics = filters(SOURCE.page(HOME))
        return [{"document_types": types, "topics": topics}], {"source_url": HOME}
    return listing(args)


def show(results: list[dict], meta: dict) -> None:
    if "matches" in meta:
        span = f", {meta['oldest_read']} to {meta['latest_data']}" if meta.get("latest_data") else ""
        print((f"{len(results)} of {meta['matches']} matching documents, newest first" if results else "No document matches")
              + f". Read {meta['documents_read']} of "
              f"{meta['catalogue_total']} in the catalogue{span}")
        for item in results:
            print(f"\n{item['published'] or 'no date'}  {item['title']}\n  {', '.join(item['types']) or 'no type'} | "
                  f"{', '.join(item['topics']) or 'no topic'}\n  {item['summary'] or 'no summary'}\n  {item['url']}")
        return
    for item in results:
        if "document_types" in item:
            print("Document types: " + ", ".join(item["document_types"]) + "\nTopics: " + ", ".join(item["topics"]))
            continue
        print(f"{item['title']}\nPublished {item['published'] or 'no date given'}. {', '.join(item['types'])} | {', '.join(item['topics'])}")
        print(f"Reference: {item['reference'] or 'none given'}\n{item['summary'] or ''}")
        print(f"File: {item['file_type'] or 'type not given'}, {item['file_size'] or 'size not given'}: {item['download'] or 'no download on the page'}")
        for text in item["contents"]:
            print(f"  {text}")
        for link in item["links"]:
            print(f"  Link: {link['label']}: {link['url']}")


def main(argv: list[str] | None = None) -> int:
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    find = sub.add_parser("list", help="documents, newest first, by words, type, topic or date")
    find.add_argument("words", nargs="*", help="words that must all be in the title, summary, type or topic")
    find.add_argument("--type", help="for example OIA, 'Cabinet paper' or 'Proactive release'; see 'filters'")
    find.add_argument("--topic", help="for example Transport or 'Local government'; see 'filters'")
    find.add_argument("--from", dest="since", type=iso_day, metavar="YYYY-MM-DD", help="published on or after this day")
    find.add_argument("--to", dest="until", type=iso_day, metavar="YYYY-MM-DD", help="published on or before this day")
    find.add_argument("--limit", type=common.count, default=20, help="most documents to show (default 20)")
    single = sub.add_parser("document", help="reference, contents and download link of one document")
    single.add_argument("url", help="address from 'list'")
    names = sub.add_parser("filters", help="the document types and topics in the catalogue")
    for command in (find, single, names):
        command.add_argument("--json", action="store_true", help="print machine-readable JSON")
    return common.run(parser, argv, SOURCE, PUBLISHER, LICENCE, answer, show)


if __name__ == "__main__":
    raise SystemExit(main())
