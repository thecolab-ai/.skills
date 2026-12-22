#!/usr/bin/env python3
"""Search NZ Commerce Commission data, cases, news, and reports.

Source: the public comcom.govt.nz website (SilverStripe CMS, server-rendered).
Keyless, read-only; no login. The whole site uses one repeated "card" component
for listings, so `search`, `cases`, and `news` share a card parser; `page` reads
any comcom page and extracts its summary and linked documents/reports (PDFs).
"""
from __future__ import annotations

import argparse
import html as htmllib
from html.parser import HTMLParser
import json
import pathlib
import datetime as dt
import re
import ssl
import sys
import unicodedata
import urllib.parse
from typing import Any

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

BASE = "https://www.comcom.govt.nz"
ALLOWED_HOSTS = ("www.comcom.govt.nz",)
DOC_EXT_RE = re.compile(r"\.(pdf|docx?|xlsx?|pptx?|csv)$", re.I)

_VOID_TAGS = frozenset({
    "area", "base", "br", "col", "embed", "hr", "img", "input",
    "link", "meta", "param", "source", "track", "wbr",
})
_SKIP_TEXT_TAGS = frozenset({"script", "style", "template"})
_BLOCK_TAGS = frozenset({
    "address", "article", "aside", "blockquote", "br", "dd", "div", "dl", "dt",
    "figcaption", "figure", "footer", "h1", "h2", "h3", "h4", "h5", "h6",
    "header", "hr", "li", "main", "nav", "ol", "p", "pre", "section",
    "table", "tbody", "td", "tfoot", "th", "thead", "tr", "ul",
})
_EMPTY_RESULTS_RE = re.compile(
    r"(?:"
    r"\bno\s+(?:search\s+)?results?\b"
    r"|\b0\s+(?:search\s+|matching\s+)?results?\b"
    r"|\bshowing\s+0\s+(?:of\s+0\s+)?(?:results?|items?|entries)\b"
    r"|\bdid\s+not\s+match\s+any\b"
    r"|\bno\s+matching\s+(?:results?|items?|entries|cases|pages|documents)\b"
    r"|\bno\s+(?:items|entries|cases|articles|news|media\s+releases)\s+"
    r"(?:found|available|match|to\s+display)\b"
    r"|\bnothing\s+found\b"
    r"|\bcould\s*(?:not|n['’]t)\s+find\s+any\b"
    r")",
    re.I,
)


class ApiError(RuntimeError):
    """Upstream/network failure with a clean human message."""

    exit_code = 5
    error_code = "upstream_error"


class InputError(ApiError):
    """Invalid user input or disallowed URL."""

    exit_code = 2
    error_code = "invalid_input"


class BlockedError(ApiError):
    """Upstream WAF/bot-block or rate limit."""

    exit_code = 4
    error_code = "blocked"


class SchemaError(ApiError):
    """Upstream HTML structure drifted from expected parser selectors."""

    exit_code = 6
    error_code = "schema_error"


def _dump_json(payload: Any) -> str:
    return json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False)


def positive_int(value: str) -> int:
    try:
        parsed = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid int value: {value!r}") from exc
    if parsed <= 0:
        raise argparse.ArgumentTypeError(f"must be a positive integer (got {parsed})")
    return parsed


def fetch(url: str, timeout: int = 20) -> str:
    ctx = ssl.create_default_context()
    try:
        return nzfetch.fetch_text(
            url,
            timeout=timeout,
            accept="text/html,*/*",
            context=ctx,
            allowed_hosts=ALLOWED_HOSTS,
        )
    except nzfetch.Blocked as e:
        raise BlockedError(f"network error contacting comcom.govt.nz: {e}") from e
    except nzfetch.FetchError as e:
        raise ApiError(str(e)) from e


def clean(text: str) -> str:
    return htmllib.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text))).strip()


def _collapse_ws(parts: list[str]) -> str:
    return re.sub(r"\s+", " ", "".join(parts)).strip()


def absolute(href: str, base: str = BASE + "/") -> str:
    raw = href.strip()
    if raw.startswith(("http://", "https://")):
        return raw
    return urllib.parse.urljoin(base, raw)


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------

def _is_document_href(href: str) -> bool:
    raw = href.strip()
    if not raw or raw.startswith("#"):
        return False
    parts = urllib.parse.urlsplit(raw)
    if parts.scheme and parts.scheme.lower() not in ("http", "https"):
        return False
    path = parts.path
    path_lower = path.lower()
    return (
        "/assets/" in path_lower
        or "/__data/" in path_lower
        or "dmsdocument" in path_lower
        or bool(DOC_EXT_RE.search(path))
    )


class _CardParser(HTMLParser):
    """Stream-parse SilverStripe `card--has-link` elements along real DOM boundaries."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[str] = []
        self.skip_depth: int | None = None
        self.visible_parts: list[str] = []
        self.raw_card_blocks = 0
        self.cards: list[dict[str, Any]] = []

        self.card_depth: int | None = None
        self.cur_href: str | None = None
        self.cur_title: str | None = None
        self.cur_status: str | None = None
        self.cur_summary: str | None = None
        self.cur_info: str | None = None
        self.captures: dict[str, tuple[int, list[str]]] = {}

    def _finish_capture(self, key: str) -> None:
        entry = self.captures.pop(key, None)
        if entry is None:
            return
        text = _collapse_ws(entry[1]) or None
        if key == "link":
            self.cur_title = text
        elif key == "status":
            self.cur_status = text
        elif key == "summary":
            self.cur_summary = text
        elif key == "info":
            self.cur_info = text

    def finalize_open_card(self) -> None:
        if self.card_depth is None:
            return
        for key in list(self.captures):
            self._finish_capture(key)
        if self.cur_href and self.cur_title:
            self.cards.append({
                "title": self.cur_title,
                "url": absolute(self.cur_href),
                "status": self.cur_status,
                "summary": self.cur_summary,
                "meta": self.cur_info,
            })
        self.card_depth = None
        self.cur_href = None
        self.cur_title = None
        self.cur_status = None
        self.cur_summary = None
        self.cur_info = None
        self.captures.clear()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        is_void = tag in _VOID_TAGS
        if not is_void:
            self.stack.append(tag)
        depth = len(self.stack)

        if self.skip_depth is not None:
            return
        if tag in _SKIP_TEXT_TAGS or "hidden" in attr_map:
            if not is_void:
                self.skip_depth = depth
            return

        if tag in _BLOCK_TAGS:
            self.visible_parts.append(" ")
            for _, buf in self.captures.values():
                buf.append(" ")

        classes = set(attr_map.get("class", "").split())
        if self.card_depth is None and "card--has-link" in classes and not is_void:
            self.raw_card_blocks += 1
            self.card_depth = depth
            self.cur_href = None
            self.cur_title = None
            self.cur_status = None
            self.cur_summary = None
            self.cur_info = None
            self.captures.clear()

        if self.card_depth is not None and not is_void:
            if tag == "a" and "card__link" in classes and self.cur_href is None and "link" not in self.captures:
                href = attr_map.get("href", "").strip()
                if href:
                    self.cur_href = href
                    self.captures["link"] = (depth, [])
            if (
                "status" not in self.captures
                and self.cur_status is None
                and any(c.startswith("card__status") for c in classes)
            ):
                self.captures["status"] = (depth, [])
            if (
                "summary" not in self.captures
                and self.cur_summary is None
                and any(c == "card__summary" or c.startswith("card__summary--") for c in classes)
            ):
                self.captures["summary"] = (depth, [])
            if (
                "info" not in self.captures
                and self.cur_info is None
                and any(c == "card__info" or c.startswith("card__info--") for c in classes)
            ):
                self.captures["info"] = (depth, [])

    def handle_data(self, data: str) -> None:
        if self.skip_depth is not None:
            return
        self.visible_parts.append(data)
        for _, buf in self.captures.values():
            buf.append(data)

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in _VOID_TAGS:
            return
        match_idx: int | None = None
        for idx in range(len(self.stack) - 1, -1, -1):
            if self.stack[idx] == tag:
                match_idx = idx
                break
        if match_idx is None:
            return
        del self.stack[match_idx:]
        new_depth = len(self.stack)

        if self.skip_depth is not None:
            if new_depth < self.skip_depth:
                self.skip_depth = None
            return

        if tag in _BLOCK_TAGS:
            self.visible_parts.append(" ")
            for _, buf in self.captures.values():
                buf.append(" ")

        for key in list(self.captures):
            cap_depth, _ = self.captures[key]
            if new_depth < cap_depth:
                self._finish_capture(key)

        if self.card_depth is not None and new_depth < self.card_depth:
            self.finalize_open_card()


class _DetailParser(HTMLParser):
    """Parse title, meta description, and document links from a ComCom detail page."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[str] = []
        self.skip_depth: int | None = None
        self.h1_text: str | None = None
        self.title_text: str | None = None
        self.description: str | None = None
        self.links: list[tuple[str, str]] = []

        self._h1_capture: tuple[int, list[str]] | None = None
        self._title_capture: tuple[int, list[str]] | None = None
        self._link_capture: tuple[int, str, list[str]] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        is_void = tag in _VOID_TAGS
        if not is_void:
            self.stack.append(tag)
        depth = len(self.stack)

        if self.skip_depth is not None:
            return
        if tag in _SKIP_TEXT_TAGS:
            if not is_void:
                self.skip_depth = depth
            return

        if tag == "meta" and self.description is None:
            if attr_map.get("name", "").strip().lower() == "description":
                content = _collapse_ws([attr_map.get("content", "")])
                if content:
                    self.description = content
            return

        if tag in _BLOCK_TAGS:
            if self._h1_capture is not None:
                self._h1_capture[1].append(" ")
            if self._link_capture is not None:
                self._link_capture[2].append(" ")

        if tag == "h1" and self.h1_text is None and self._h1_capture is None and not is_void:
            self._h1_capture = (depth, [])
        elif tag == "title" and self.title_text is None and self._title_capture is None and not is_void:
            self._title_capture = (depth, [])
        elif tag == "a" and self._link_capture is None and not is_void:
            href = attr_map.get("href", "").strip()
            if href:
                self._link_capture = (depth, href, [])

    def handle_data(self, data: str) -> None:
        if self.skip_depth is not None:
            return
        if self._h1_capture is not None:
            self._h1_capture[1].append(data)
        if self._title_capture is not None:
            self._title_capture[1].append(data)
        if self._link_capture is not None:
            self._link_capture[2].append(data)

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in _VOID_TAGS:
            return
        match_idx: int | None = None
        for idx in range(len(self.stack) - 1, -1, -1):
            if self.stack[idx] == tag:
                match_idx = idx
                break
        if match_idx is None:
            return
        del self.stack[match_idx:]
        new_depth = len(self.stack)

        if self.skip_depth is not None:
            if new_depth < self.skip_depth:
                self.skip_depth = None
            return

        if tag in _BLOCK_TAGS:
            if self._h1_capture is not None:
                self._h1_capture[1].append(" ")
            if self._link_capture is not None:
                self._link_capture[2].append(" ")

        if self._h1_capture is not None and new_depth < self._h1_capture[0]:
            text = _collapse_ws(self._h1_capture[1])
            if text:
                self.h1_text = text
            self._h1_capture = None
        if self._title_capture is not None and new_depth < self._title_capture[0]:
            text = _collapse_ws(self._title_capture[1])
            if text:
                self.title_text = text
            self._title_capture = None
        if self._link_capture is not None and new_depth < self._link_capture[0]:
            _, href, buf = self._link_capture
            self.links.append((href, _collapse_ws(buf)))
            self._link_capture = None


def parse_cards(html: str, limit: int) -> list[dict[str, Any]]:
    if limit <= 0:
        raise ValueError(f"limit must be a positive integer (got {limit})")
    parser = _CardParser()
    parser.feed(html)
    parser.close()
    parser.finalize_open_card()

    if parser.cards:
        return parser.cards[:limit]
    if parser.raw_card_blocks > 0:
        raise SchemaError(
            "source schema changed: found card--has-link blocks but could not parse any result cards"
        )
    visible = _collapse_ws(parser.visible_parts)
    if visible and _EMPTY_RESULTS_RE.search(visible):
        return []
    raise SchemaError(
        "source schema changed: no result cards (card--has-link) or empty-results marker found in HTML"
    )


def parse_detail(html: str, url: str) -> dict[str, Any]:
    parser = _DetailParser()
    parser.feed(html)
    parser.close()

    base = url if url.startswith(("http://", "https://")) else BASE + "/"
    docs: list[dict[str, str]] = []
    seen: set[str] = set()
    for href, text in parser.links:
        if not _is_document_href(href):
            continue
        full = absolute(href, base=base)
        if full in seen:
            continue
        seen.add(full)
        path_name = urllib.parse.urlsplit(full).path.rsplit("/", 1)[-1]
        label = text or path_name or full
        docs.append({"name": label, "url": full})

    title = parser.h1_text or parser.title_text
    summary = parser.description
    if title is None and summary is None and not docs:
        raise SchemaError(
            "source schema changed: could not parse page title, summary, or documents from HTML"
        )
    return {
        "title": title,
        "url": url,
        "summary": summary,
        "documents": docs,
    }


# ---------------------------------------------------------------------------
# Keyword matching
# ---------------------------------------------------------------------------

_NAME_FORMS = {"ltd": "limited", "co": "company", "corp": "corporation", "inc": "incorporated"}


def words(text: str) -> list[str]:
    """Lower-case words with macrons folded and company suffixes in one form."""
    folded = unicodedata.normalize("NFKD", text.casefold())
    folded = "".join(ch for ch in folded if not unicodedata.combining(ch))
    folded = re.sub(r"['’]s\b|['’]", "", folded)
    return [_NAME_FORMS.get(word, word) for word in re.findall(r"[a-z0-9]+", folded)]


def keyword_match(text: str, keyword: str) -> str | None:
    """"phrase" when the keyword's words stand together in the text, "words_apart" when they are all there but not together.

    Words apart are not a name: a page that mentions Citizens Advice and insurance is not about Citizens Insurance.
    The site's own search is fuzzy: "Downer" also returns Tower and Power.
    """
    wanted, have = words(keyword), words(text)
    while len(wanted) > 1 and wanted[-1] in set(_NAME_FORMS.values()):
        wanted.pop()  # "Trade Me Ltd" is the "Trade Me" on the register
    if not wanted:
        return None

    def same(word: str, other: str) -> bool:
        return word == other or word + "s" == other or (len(word) > 3 and word == other + "s")

    size = len(wanted)
    if any(all(map(same, wanted, have[i:i + size])) for i in range(len(have) - size + 1)):
        return "phrase"
    joined = "".join(wanted)  # "TradeMe" and "Trade Me", but not "a NZ" for "ANZ"
    if any("".join(have[i:j]) == joined and all(len(word) > 1 for word in have[i:j])
           for i in range(len(have)) for j in range(i + 1, min(i + 5, len(have)) + 1)):
        return "phrase"
    return "words_apart" if all(any(same(word, other) for other in have) for word in wanted) else None


def matches_keyword(text: str, keyword: str) -> bool:
    return keyword_match(text, keyword) is not None


def card_text(card: dict[str, Any]) -> str:
    return " ".join(str(card.get(key) or "") for key in ("title", "summary", "meta"))


def case_page_text(html: str) -> str:
    """The case's own content without the section menu, plus its timeline entries
    and document titles, which the page keeps in a JSON attribute."""
    main = re.search(r"<main\b[^>]*>(.*?)</main>", html, re.I | re.S)
    if not main:
        raise SchemaError("source schema changed: case page has no main content")
    body = re.sub(r"<(script|style|nav)\b.*?</\1>", " ", main.group(1), flags=re.I | re.S)
    parts = [clean(body)]

    def collect(node: Any) -> None:
        if isinstance(node, list):
            for item in node:
                collect(item)
        elif isinstance(node, dict):
            for key, value in node.items():
                if key in {"title", "summary", "text", "File.Title"} and isinstance(value, str):
                    parts.append(clean(value))
                else:
                    collect(value)

    for raw in re.findall(r'<project-block\b[^>]*?\bproject="([^"]*)"', main.group(1), re.S):
        timeline = htmllib.unescape(raw).strip()
        if not timeline:
            continue
        try:
            collect(json.loads(timeline))
        except json.JSONDecodeError as exc:
            raise SchemaError("source schema changed: case timeline could not be read") from exc
    return " ".join(parts)


def result_total(html: str) -> int | None:
    match = re.search(r':total="(\d+)"', html)
    return int(match.group(1)) if match else None


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

def cmd_search(args: argparse.Namespace) -> int:
    url = f"{BASE}/search/?q=" + urllib.parse.quote(args.query)
    page = fetch(url)
    cards = parse_cards(page, args.limit)
    for card in cards:
        card["match"] = "card_text" if matches_keyword(card_text(card), args.query) else "unconfirmed"
    payload = {
        "query": args.query,
        "source": url,
        "retrieved_at": now_iso(),
        "count": len(cards),
        "site_total": result_total(page),
        "note": SEARCH_NOTE,
        "results": cards,
    }
    if args.json:
        print(_dump_json(payload))
    else:
        print(f"Commerce Commission search for {args.query!r} ({len(cards)})")
        for c in cards:
            print(f"\n  {c['title']}" + ("" if c["match"] == "card_text" else "  [search term not seen in title or summary]"))
            if c.get("summary"):
                print(f"    {c['summary'][:140]}")
            print(f"    {c['url']}")
        print(f"\n{SEARCH_NOTE}")
    return 0


SEARCH_NOTE = (
    "The site's search is fuzzy and returns lookalike names. A result marked 'unconfirmed' does not show the search "
    "term in its title or summary; do not treat it as being about that name. Only the first page is read, and "
    "file results are not listed."
)
CASE_PAGE_SIZE = 50
CASE_MAX_PAGES = 3
CASE_MAX_PAGE_CHECKS = 10


def now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def find_cases(keyword: str, limit: int) -> dict[str, Any]:
    """Case register entries that contain the keyword, with the site's looser hits counted apart."""
    if not words(keyword):
        raise InputError("--keyword must contain a letter or number")
    source = f"{BASE}/case-register/?" + urllib.parse.urlencode({"q": keyword, "size": CASE_PAGE_SIZE})
    hits: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    total: int | None = None
    for page_no in range(1, CASE_MAX_PAGES + 1):
        page = fetch(source + (f"&page={page_no}" if page_no > 1 else ""))
        total = result_total(page) if page_no == 1 else total
        if total is None:
            raise SchemaError("source schema changed: the case register did not state a result total")
        if total == 0:
            break
        previous_count = len(hits)
        for card in parse_cards(page, CASE_PAGE_SIZE):
            url = card["url"]
            if "/case-register/" in url and url not in seen_urls:
                seen_urls.add(url)
                hits.append(card)
        if len(hits) == previous_count or len(hits) >= total:
            break
    assert total is not None
    if total and not hits:
        raise SchemaError(f"source schema changed: the site reports {total} cases but none could be read")

    checked = 0
    unchecked: list[dict[str, Any]] = []
    notes: list[str] = []
    loose: list[dict[str, Any]] = []
    for hit in hits:
        on_card = keyword_match(card_text(hit), keyword)
        if on_card == "phrase":
            hit["match"] = "card_text"
        elif checked < CASE_MAX_PAGE_CHECKS:
            checked += 1
            try:
                on_page = keyword_match(case_page_text(fetch(hit["url"])), keyword)
            except ApiError as exc:
                notes.append(f"Could not check the detail for {hit['title']} ({hit['url']}): {exc}")
                hit["match"] = "unchecked"
            else:
                hit["match"] = "case_page" if on_page == "phrase" else "words_apart" if on_page or on_card else "fuzzy"
        elif on_card:
            hit["match"] = "words_apart"
        else:
            hit["match"] = "unchecked"
        if hit["match"] == "fuzzy":
            loose.append(hit)
        elif hit["match"] == "unchecked":
            unchecked.append(hit)
    found = [hit for hit in hits if hit["match"] in {"card_text", "case_page", "words_apart"}]
    apart = sum(hit["match"] == "words_apart" for hit in found)
    unread = max(total - len(hits), 0)
    if apart:
        notes.append(
            f"{apart} case(s) marked words_apart have the words of {keyword!r}, but not together. If it is a name, those cases may "
            "be about someone else."
        )
    if loose:
        notes.append(
            f"The site's search also returned {len(loose)} looser hit(s) that do not contain {keyword!r}. They are left out."
        )
    if unchecked:
        notes.append(
            f"{len(unchecked)} hit(s) could not be fully checked, so a case that only mentions {keyword!r} in the text could be missing."
        )
    if unread:
        notes.append(f"{unread} further site hit(s) were not read, so this list is incomplete.")
    if not found:
        notes.append(
            f"No case register entry containing {keyword!r} was found. Some entries are titled 'Withheld', so this does not "
            "prove there is no case."
        )
        if loose:
            notes.append("The looser hits are listed because nothing matched: check whether one is the same business under another name.")
    return {
        "source": source,
        "site_total": total,
        "matched": len(found),
        "loose_hits_excluded": len(loose),
        "hits_not_checked": len(unchecked) + unread,
        "complete": not unchecked and not unread and len(found) <= limit and (bool(found) or not loose),
        "notes": notes,
        "results": found[:limit],
        "loose_hits": [{"title": hit["title"], "url": hit["url"], "match": hit["match"]} for hit in [*loose, *unchecked]],
    }


def cmd_cases(args: argparse.Namespace) -> int:
    if args.keyword is not None:
        found = find_cases(args.keyword, args.limit)
        if not args.include_loose and found["results"]:
            del found["loose_hits"]
    else:
        source = f"{BASE}/case-register/case-register-entries/"
        page = fetch(source)
        recent = parse_cards(page, args.limit)
        total = result_total(page)
        found = {
            "source": source,
            "site_total": total,
            "complete": total is not None and len(recent) >= total,
            "notes": ["Most recent entries only (one page)."],
            "results": recent,
        }
    cards = found["results"]
    payload = {"keyword": args.keyword, "retrieved_at": now_iso(), "count": len(cards), **found}
    if args.json:
        print(_dump_json(payload))
    else:
        kw = f" matching {args.keyword!r}" if args.keyword else ""
        print(f"Commerce Commission case register{kw} ({len(cards)})")
        for c in cards:
            status = f"[{c['status']}] " if c.get("status") else ""
            meta = f" — {c['meta']}" if c.get("meta") else ""
            print(f"\n  {status}{c['title']}{meta}")
            print(f"    {c['url']}")
        for hit in found.get("loose_hits", []):
            print(f"\n  ({hit['match']}) {hit['title']}\n    {hit['url']}")
        print()
        for note in found["notes"]:
            print(note)
        print(f"Source: {found['source']} (retrieved {payload['retrieved_at']})")
    return 0


def cmd_news(args: argparse.Namespace) -> int:
    source = f"{BASE}/news-and-media/news-and-events/"
    if args.year:
        source += f"{args.year}/"
    cards = parse_cards(fetch(source), args.limit)
    payload = {"year": args.year, "source": source, "count": len(cards), "results": cards}
    if args.json:
        print(_dump_json(payload))
    else:
        print(f"Commerce Commission news & media ({len(cards)})")
        for c in cards:
            print(f"\n  {c['title']}")
            if c.get("summary"):
                print(f"    {c['summary'][:140]}")
            print(f"    {c['url']}")
    return 0


def cmd_page(args: argparse.Namespace) -> int:
    ref = args.url.strip()
    url = ref if "://" in ref else absolute(ref if ref.startswith("/") else "/" + ref)
    try:
        parsed = urllib.parse.urlparse(url)
        port = parsed.port
    except ValueError as exc:
        raise InputError(f"invalid URL: {args.url!r}") from exc
    if (
        parsed.scheme != "https"
        or (parsed.hostname or "").lower() != "www.comcom.govt.nz"
        or parsed.username is not None
        or parsed.password is not None
        or port not in (None, 443)
    ):
        raise InputError("page only fetches https://www.comcom.govt.nz URLs")
    detail = parse_detail(fetch(url), url)
    docs = detail["documents"][: args.limit]
    if args.json:
        print(_dump_json({**detail, "documents": docs}))
    else:
        print(detail.get("title") or url)
        print(f"  {url}")
        if detail.get("summary"):
            print(f"\n  {detail['summary']}")
        if docs:
            print(f"\n  Documents ({len(docs)}):")
            for d in docs:
                print(f"    {d['name']}")
                print(f"      {d['url']}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        description="Search NZ Commerce Commission cases, news, and reports (comcom.govt.nz)."
    )
    sub = ap.add_subparsers(dest="command", required=True)

    p_search = sub.add_parser("search", help="site-wide search across cases, decisions, reports, guidelines")
    p_search.add_argument("query", help="search terms, e.g. 'grocery market study'")
    p_search.add_argument("--limit", type=positive_int, default=20, help="max results (default 20)")
    p_search.add_argument("--json", action="store_true", help="emit JSON")
    p_search.set_defaults(func=cmd_search)

    p_cases = sub.add_parser("cases", help="case register entries (recent, or filtered by keyword)")
    p_cases.add_argument("-k", "--keyword", help="only entries that contain this keyword")
    p_cases.add_argument("--include-loose", action="store_true", help="with --keyword, also list the site's looser hits, labelled")
    p_cases.add_argument("--limit", type=positive_int, default=20, help="max entries (default 20)")
    p_cases.add_argument("--json", action="store_true", help="emit JSON")
    p_cases.set_defaults(func=cmd_cases)

    p_news = sub.add_parser("news", help="news, media releases, and report announcements")
    p_news.add_argument("--year", type=int, help="filter to a calendar year, e.g. 2026")
    p_news.add_argument("--limit", type=positive_int, default=20, help="max items (default 20)")
    p_news.add_argument("--json", action="store_true", help="emit JSON")
    p_news.set_defaults(func=cmd_news)

    p_page = sub.add_parser("page", help="fetch a comcom page/case and list its documents (reports/PDFs)")
    p_page.add_argument("url", help="comcom.govt.nz URL or path, e.g. /case-register/case-register-entries/asb-bank-ltd/")
    p_page.add_argument("--limit", type=positive_int, default=50, help="max documents to list (default 50)")
    p_page.add_argument("--json", action="store_true", help="emit JSON")
    p_page.set_defaults(func=cmd_page)

    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except ApiError as e:
        if getattr(args, "json", False):
            print(_dump_json({"error": e.error_code, "message": str(e)}), file=sys.stderr)
        else:
            print(f"nz-comcom: {e}", file=sys.stderr)
        return e.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
