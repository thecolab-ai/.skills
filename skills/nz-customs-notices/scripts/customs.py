#!/usr/bin/env python3
"""Fetch and read public New Zealand Customs pages, and run one command on them."""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import cli_args  # noqa: E402
import empty_page  # noqa: E402
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402
from provenance import error_envelope, provenance, result_envelope  # noqa: E402

SITE = "https://www.customs.govt.nz"
SITEMAP = SITE + "/sitemap"
HOSTS = {"www.customs.govt.nz"}
PUBLISHER = "New Zealand Customs Service"
LICENCE = ("This work is based on/includes New Zealand Customs data which is licensed by New Zealand Customs "
           "Service for re-use under the Creative Commons Attribution 4.0 International licence.")
INVISIBLE = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff\u00ad"))
BLOCKS = {"p", "div", "section", "blockquote", "ul", "ol", "table", "tbody", "thead", "tfoot", "caption", "details",
          "h1", "h2", "h3", "h4", "h5", "h6", "li", "tr", "td", "th", "hr", "dl", "dt", "dd", "figure"}
PAGE_SIZE = 100
SKIP = {"script", "style", "noscript", "svg", "button", "template", "summary", "img"}


class InputError(ValueError):
    """The question cannot be asked: exit 2."""


class Changed(ValueError):
    """The source answered, but not in the published layout: exit 6."""


class Parser(argparse.ArgumentParser):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault("allow_abbrev", False)
        super().__init__(*args, **kwargs)

    def error(self, message):
        raise InputError(message)


def fetch(url: str, *, max_bytes: int = 20_000_000) -> bytes:
    """One bounded read. A redirect to another page is not taken for the answer."""
    try:
        body, _type, _final = nzfetch.fetch_bytes(url, timeout=20, allowed_hosts=HOSTS, max_bytes=max_bytes,
                                                  expect_json=False, same_page=True)
    except (nzfetch.FetchError, nzfetch.WrongPage) as exc:
        exc.url = url
        raise
    return body


def fetch_json(url: str) -> dict:
    body = fetch(url)
    try:
        return empty_page.no_error(json.loads(body.decode("utf-8")))
    except ValueError as exc:
        error = Changed(f"invalid or unsuccessful JSON response: {exc}")
        error.url = url
        raise error from exc


def squash(text: str) -> str:
    """One line, without the invisible characters the site's editor leaves behind."""
    return " ".join(text.translate(INVISIBLE).split())


def fold(text: str) -> str:
    """For comparing only: no case, accents or punctuation."""
    plain = "".join(c for c in unicodedata.normalize("NFKD", squash(text)) if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", plain.casefold()).split())


def has_words(query: str, text: str) -> bool:
    """Every word asked for starts a word in the text. "Normans" and "NZ" also find "Norman's" and "N.Z."."""
    held = " " + fold(text) + " " + fold(re.sub(r"['’.]", "", text))
    return all(" " + word in held for word in fold(query).split())


def words(value: str) -> str:
    if not fold(value):
        raise argparse.ArgumentTypeError("must contain letters or numbers")
    return squash(value)


def capped(rows: list, limit: int, facts: dict) -> list:
    """The first rows, saying how many there were."""
    facts["total"] = len(rows)
    facts["truncated"] = len(rows) > limit
    if facts["truncated"]:
        facts.setdefault("notes", []).append(f"Only the first {limit} of {len(rows)} matches are shown. Raise --limit for more.")
    return rows[:limit]


def text_of(node) -> str:
    """All the text in an element on one line. Block elements and line breaks separate words."""
    parts: list[str] = []

    def walk(item):
        for child in item.children:
            if isinstance(child, str):
                parts.append(child)
            elif child.tag == "br":
                parts.append(" ")
            elif child.tag not in SKIP:
                gap = child.tag in BLOCKS
                parts.append(" " if gap else "")
                walk(child)
                parts.append(" " if gap else "")

    walk(node)
    return squash("".join(parts))


def grid(table, *, across: bool = True) -> list[list[str]]:
    """A table's cells as text, with merged cells repeated in every row they cover, and in every column if ``across``."""
    rows, held = [], {}
    for tr in (n for n in table.walk() if n.tag == "tr"):
        row, cells = [], [c for c in tr.children if not isinstance(c, str) and c.tag in ("td", "th")]
        while cells or len(row) in held:
            at = len(row)
            if at in held:
                text, left = held.pop(at)
                if left > 1:
                    held[at] = (text, left - 1)
                row.append(text)
                continue
            cell = cells.pop(0)
            text = text_of(cell)
            wide, deep = (int(cell.get(name)) if cell.get(name).isdigit() else 1 for name in ("colspan", "rowspan"))
            for step in range(min(max(wide, 1), 50)):
                text = text if across or not step else ""
                if deep > 1:
                    held[at + step] = (text, deep - 1)
                row.append(text)
        rows.append(row)
    return rows


def _link(node, base: str) -> dict | None:
    href = node.get("href").strip()
    text = text_of(node)
    if not href or not text or href.startswith(("#", "mailto:", "tel:", "javascript:")):
        return None
    return {"text": text, "url": urljoin(base, href)}


def lines_of(node, base: str = SITE) -> list[dict]:
    """The element's text in page order: headings, paragraphs, list items with their depth, and table rows."""
    out: list[dict] = []
    buffer: list[str] = []
    links: list[dict] = []

    def flush(kind, depth):
        text = squash("".join(buffer))
        buffer.clear()
        if text:
            out.append({"kind": kind, "depth": depth, "text": text, "links": links[:]})
            links.clear()
            return "text", depth
        return kind, depth

    def walk(item, kind, depth):
        for child in item.children:
            if isinstance(child, str):
                buffer.append(child)
            elif child.tag == "br":
                buffer.append(" ")
            elif child.tag in SKIP:
                continue
            elif re.fullmatch(r"h[1-6]", child.tag):
                kind, depth = flush(kind, depth)
                walk(child, "heading", int(child.tag[1]))
                flush("heading", int(child.tag[1]))
            elif child.tag == "table":
                kind, depth = flush(kind, depth)
                rows = [text_of(n) for n in child.walk() if n.tag == "caption"]
                rows += [" | ".join(cells) for cells in grid(child, across=False) if any(cells)]
                found = links_of(child, base)
                out.extend({"kind": "row", "depth": 0, "text": text, "links": [] if at else found} for at, text in enumerate(rows))
            elif child.tag in BLOCKS:
                kind, depth = flush(kind, depth)
                if child.tag == "li":
                    walk(child, "item", depth)
                    flush("item", depth)
                elif child.tag in ("ul", "ol"):
                    walk(child, "text", depth + 1)
                    flush("text", depth + 1)
                else:
                    kind, depth = walk(child, kind, depth)
                    kind, depth = flush(kind, depth)
            else:
                walk(child, kind, depth)
                link = _link(child, base) if child.tag == "a" else None
                if link and link not in links:
                    links.append(link)
        return kind, depth

    walk(node, "text", 0)
    flush("text", 0)
    return out


def written(lines: list[dict]) -> str:
    """Lines as plain text, with list items indented so nested conditions stay with their parent."""
    return "\n".join(("  " * (line["depth"] - 1) + "- " if line["kind"] == "item" else "") + line["text"] for line in lines)


def links_of(node, base: str) -> list[dict]:
    found = []
    for item in node.walk():
        link = _link(item, base) if item.tag == "a" else None
        if link and link not in found:
            found.append(link)
    return found


def sections(lines: list[dict], top: str) -> list[dict]:
    """Lines grouped under their nearest heading. ``under`` holds the headings above it, outermost first."""
    out, path = [], [(0, top)]
    current: list[dict] = []

    def close():
        if current:
            out.append({"heading": path[-1][1], "under": [name for _level, name in path[:-1]], "text": written(current),
                        "links": [link for i, line in enumerate(current) for link in line["links"]
                                  if not any(link in earlier["links"] for earlier in current[:i])]})
            current.clear()

    for line in lines:
        if line["kind"] == "heading":
            close()
            while path[-1][0] >= line["depth"]:
                path.pop()
            path.append((line["depth"], line["text"]))
        else:
            current.append(line)
    close()
    return out


class Page:
    """The main column of one Customs page."""

    def __init__(self, markup: str, url: str):
        self.url = url
        if markup.count("</html>") != 1 or markup.count('<main id="main">') != 1 or markup.count("</main>") != 1:
            raise Changed("the page is incomplete or no longer has one main section")
        body = markup.split('<main id="main">')[1].split("</main>")[0]
        self.main = empty_page.read(f"<html><body>{body}</body></html>").root
        titles = [text_of(n) for n in self.main.walk() if n.tag == "h1"]
        if len(titles) != 1 or not titles[0]:
            raise Changed("the page has no single title")
        self.title = titles[0]
        stamp = re.findall(r"Page updated: (\d{1,2}\.\d\d[ap]m \d{1,2} [A-Z][a-z]+ \d{4})\s*<", markup)
        self.updated = datetime.strptime(stamp[0], "%I.%M%p %d %B %Y").isoformat(timespec="minutes") if len(stamp) == 1 else None

    def find(self, tag: str, css: str = "") -> list:
        return [n for n in self.main.walk() if n.tag == tag and (not css or css in n.classes())]

    def body(self) -> list:
        """The text blocks an editor fills in, outside any menu."""
        return [n for n in self.find("div", "rte") if not any("rte" in up.classes() for up in n.parent.up())]

    def accordions(self) -> list[tuple[str, object]]:
        out = []
        for panel in self.find("details"):
            label = [text_of(n) for n in panel.walk() if "accordion__label" in n.classes()]
            content = [n for n in panel.walk() if "accordion__content" in n.classes()]
            if len(label) != 1 or len(content) != 1:
                raise Changed("a page section has lost its heading or text")
            out.append((label[0], content[0]))
        return out


def page(url: str, title: str) -> Page:
    found = Page(fetch(url).decode("utf-8", "replace"), url)
    if found.title.casefold() != title.casefold():
        raise Changed(f"expected the page {title!r}, got {found.title!r}")
    return found


def listing(url: str, title: str, notes: list[str]) -> tuple[list[dict], dict]:
    """Every item in the list a Customs page loads, newest first as published, with the counts for ``meta``."""
    found = page(url, title)
    boxes = [n for n in found.main.walk() if n.get("data-api") in ("/api/news/items", "/api/listing/items")]
    if len(boxes) != 1:
        raise Changed("the page no longer says where its list comes from")
    key, attribute = ("parentId", "data-parent-id") if "news" in boxes[0].get("data-api") else ("category", "data-category")
    if not re.fullmatch(r"[0-9a-f]+", boxes[0].get(attribute)):
        raise Changed("the page no longer names its list")
    api = f"{SITE}{boxes[0].get('data-api')}?{key}={boxes[0].get(attribute)}&pageNumber=%d&pageSize={PAGE_SIZE}&sortAscending=true&sortBy=Recent"
    items, seen, bad, number, total = [], set(), [], 0, None
    while total is None or number * PAGE_SIZE < total:
        number += 1
        data = fetch_json(api % number)
        rows = data.get("results") if isinstance(data, dict) else None
        if not isinstance(rows, list) or type(data.get("totalResults")) is not int or data.get("pageNumber") != number:
            raise Changed("the list's replies have a new layout")
        if total is not None and total != data["totalResults"]:
            raise Changed("the list size changed between pages")
        total = data["totalResults"]
        if total < 0 or len(rows) > total - (number - 1) * PAGE_SIZE:
            raise Changed("the list count contradicts the returned items")
        if number * PAGE_SIZE < total and len(rows) != PAGE_SIZE or total > 20 * PAGE_SIZE:
            raise Changed(f"page {number} of the list held {len(rows)} items when {PAGE_SIZE} were due")
        for row in rows:
            name = squash(str(row.get("title") or "")) if isinstance(row, dict) else ""
            link = str(row.get("url") or "") if isinstance(row, dict) else ""
            if not name or not re.match(r"/(?!/)|https?://", link):
                bad.append(name or link or "an item with no title")
                continue
            identity = row.get("id")
            if type(identity) not in (str, int) or identity == "":
                identity = None
            key = identity if identity is not None else ("url", link)
            if key in seen:
                continue
            seen.add(key)
            try:
                when = datetime.strptime(str(row.get("publishDate")), "%d %b %Y").date().isoformat()
            except ValueError:
                when = None
            items.append({"id": identity, "title": name, "summary": squash(str(row.get("description") or "")) or None,
                          "published": when, "url": urljoin(SITE, link)})
    if total and not items:
        raise Changed(f"Customs counts {total} items but none could be read")
    undated = [item["title"] for item in items if item["published"] is None]
    if undated:
        notes.append(f"{len(undated)} item(s) have no readable date: {'; '.join(undated[:5])}.")
    if bad:
        notes.append(f"{len(bad)} item(s) had no title or link and were left out: {'; '.join(bad[:5])}.")
    if len(items) + len(bad) < total:
        notes.append(f"Customs counts {total} items but sent {len(items) + len(bad)} different ones.")
    facts = {"source_url": url, "api_url": api % 1, "published_items": total, "skipped": len(bad),
             "partial": len(items) < total, "notes": notes}
    dated = [item["published"] for item in items if item["published"]]
    if dated:
        facts["latest_data"] = max(dated)
    return items, facts


def between(rows: list[dict], since, until) -> list[dict]:
    """Rows published in a span of days. A row with no date cannot be placed, so it is left out of a dated question."""
    if since and until and since > until:
        raise InputError("--since is after --until")
    return [row for row in rows if (not since and not until) or (row["published"] and
            (not since or row["published"] >= since.isoformat()) and (not until or row["published"] <= until.isoformat()))]


def sitemap_date(url: str, notes: list[str]) -> str | None:
    """When the sitemap says the page last changed. A second source: its failure is noted, not fatal."""
    try:
        text = fetch(SITEMAP).decode("utf-8", "replace")
    except (nzfetch.FetchError, nzfetch.WrongPage) as exc:
        notes.append(f"The sitemap's change date could not be read: {exc}")
        return None
    found = re.search(r"<loc>\s*" + re.escape(url) + r"/?\s*</loc>\s*<lastmod>([^<]+)</lastmod>", text)
    if not found:
        notes.append("The sitemap gives no change date for this page.")
        return None
    try:
        when = datetime.fromisoformat(found[1].strip().replace("&#x2B;", "+").replace("Z", "+00:00"))
    except ValueError:
        notes.append("The sitemap's change date for this page is unreadable.")
        return None
    return when.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def dates(found: Page, notes: list[str]) -> dict:
    """The page's own update line beside the sitemap's change date. The later one is the data date."""
    changed = sitemap_date(found.url, notes)
    facts = {"page_updated": found.updated, "sitemap_modified": changed}
    days = [found.updated[:10]] if found.updated else []
    if changed:
        days.append(datetime.fromisoformat(changed.replace("Z", "+00:00")).astimezone(NZ).date().isoformat())
    if days:
        facts["latest_data"] = max(days)
        if len(days) == 2 and days[0] != days[1]:
            notes.append(f"The page says it was updated {days[0]}, the site's own index says {days[1]}. Neither says what changed.")
    else:
        notes.append("Customs gives no date for this page.")
    return facts


def positive(value: str) -> int:
    if not re.fullmatch(r"[1-9]\d{0,3}", value):
        raise argparse.ArgumentTypeError("must be a whole number from 1 to 9999")
    return int(value)


def day(value: str):
    try:
        found = datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        found = None
    if found is None or found.isoformat() != value:
        raise argparse.ArgumentTypeError("must be a real date written YYYY-MM-DD")
    return found


def nz_now() -> datetime:
    return datetime.now(timezone.utc).astimezone(NZ)


def run(argv, parser: Parser, home: str, show) -> int:
    """Parse, answer and print. The handler returns (rows, facts); facts go into ``meta``."""
    argv = sys.argv[1:] if argv is None else list(argv)
    url, retry = home, None
    try:
        args = cli_args.parse(parser, argv)
        rows, facts = args.handler(args)
        meta = provenance(facts.pop("source_url", home), PUBLISHER, licence=LICENCE, latest_data=facts.pop("latest_data", None))
        when = datetime.fromisoformat(meta["retrieved_at"].replace("Z", "+00:00")).astimezone(NZ)
        meta.update(retrieved_at_nz=when.isoformat(timespec="seconds"), time_zone="Pacific/Auckland", returned=len(rows), **facts)
        if "--json" in argv:
            print(json.dumps(result_envelope(rows, meta), ensure_ascii=False, indent=2))
            return 0
        for row in rows:
            print(show(row) + "\n")
        if not rows:
            print("No matching records.\n")
        if meta.get("partial"):
            print("PARTIAL ANSWER: see the notes.")
        for note in meta.get("notes", []):
            print(f"Note: {note}")
        counted = f" of {meta['total']}" if "total" in meta else ""
        print(f"{len(rows)}{counted} shown | Data date: {meta.get('latest_data', 'not stated')} | "
              f"Retrieved {when:%d %b %Y %H:%M %Z}")
        print(meta["source_url"] + "\n" + LICENCE)
        return 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code, message = (4 if isinstance(exc, nzfetch.Blocked) else 5), f"network error: {exc}"
        url, retry = getattr(exc, "url", url), exc.retry_after
    except ValueError as exc:
        code, message = 6, f"the Customs source has changed or is incomplete: {exc}"
        url = getattr(exc, "url", url)
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(url, PUBLISHER, licence=LICENCE), retry_after=retry), ensure_ascii=False))
    else:
        print(f"error: {message}\n{url}", file=sys.stderr)
    return code
