#!/usr/bin/env python3
"""NZ News RSS aggregator CLI.

Read-only stdlib wrapper aggregating RSS/Atom feeds from major New Zealand
news websites. Provides headlines, search, source status, and summary.
"""
from __future__ import annotations

import argparse
import datetime as dt
from email.utils import parsedate_to_datetime
import functools
import html
import html.entities
import json
import re
import pathlib
import sys
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any
from xml.parsers import expat

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

DEFAULT_TIMEOUT = 10

# Feed definitions
FEEDS = [
    {"id": "herald",         "name": "NZ Herald",       "url": "https://rss.nzherald.co.nz/rss/xml/nzhrsscid_000000001.xml", "format": "rss"},
    {"id": "stuff",          "name": "Stuff",            "url": "https://www.stuff.co.nz/rss",                                "format": "atom"},
    {"id": "rnz",            "name": "RNZ",              "url": "https://www.rnz.co.nz/rss/news.xml",                         "format": "rss"},
    {"id": "rnz-politics",   "name": "RNZ Politics",     "url": "https://www.rnz.co.nz/rss/political.xml",                    "format": "rss", "category": "politics"},
    {"id": "rnz-business",   "name": "RNZ Business",     "url": "https://www.rnz.co.nz/rss/business.xml",                     "format": "rss", "category": "business"},
    {"id": "rnz-national",   "name": "RNZ National",     "url": "https://www.rnz.co.nz/rss/national.xml",                     "format": "rss", "category": "national"},
    {"id": "rnz-world",      "name": "RNZ World",        "url": "https://www.rnz.co.nz/rss/world.xml",                        "format": "rss", "category": "world"},
    {"id": "rnz-sport",      "name": "RNZ Sport",        "url": "https://www.rnz.co.nz/rss/sport.xml",                        "format": "rss", "category": "sport"},
    {"id": "rnz-te-ao-maori","name": "RNZ Te Ao Maori",  "url": "https://www.rnz.co.nz/rss/te-ao-maori.xml",                  "format": "rss", "category": "te-ao-maori"},
    {"id": "newsroom",       "name": "Newsroom",         "url": "https://www.newsroom.co.nz/rss",                             "format": "rss"},
    {"id": "spinoff",        "name": "The Spinoff",      "url": "https://thespinoff.co.nz/api/rss",                           "format": "atom"},
    {"id": "interest",       "name": "Interest.co.nz",   "url": "https://www.interest.co.nz/rss",                             "format": "rss"},
]

PRIMARY_FEED_IDS = ["herald", "stuff", "rnz", "newsroom", "spinoff", "interest"]
FEED_BY_ID = {f["id"]: f for f in FEEDS}

try:
    from zoneinfo import ZoneInfo
    NZ_TZ: dt.tzinfo = ZoneInfo("Pacific/Auckland")
except Exception:
    NZ_TZ = dt.timezone(dt.timedelta(hours=12), name="Pacific/Auckland")


def die(message: str, code: int = 1) -> None:
    print(f"nz-news: {message}", file=sys.stderr)
    raise SystemExit(code)


def positive_int(raw: str) -> int:
    try:
        v = int(raw)
    except ValueError:
        raise argparse.ArgumentTypeError(f"Expected positive integer, got: {raw}")
    if v <= 0:
        raise argparse.ArgumentTypeError(f"Expected positive integer, got: {raw}")
    return v


def positive_number(raw: str) -> float:
    try:
        v = float(raw)
    except ValueError:
        raise argparse.ArgumentTypeError(f"Expected positive number, got: {raw}")
    if not (v > 0 and v != float("inf")):
        raise argparse.ArgumentTypeError(f"Expected positive number, got: {raw}")
    return v


def parse_since_date(raw: str) -> str:
    try:
        parsed = dt.datetime.fromisoformat(raw.replace("Z", "+00:00"))
        return parsed.isoformat()
    except Exception:
        raise argparse.ArgumentTypeError(f"Expected ISO date or date-time, got: {raw}")


def parse_csv_list(raw: str) -> list[str]:
    values = [v.strip() for v in raw.split(",") if v.strip()]
    if not values:
        raise argparse.ArgumentTypeError("Expected a comma-separated list with at least one value.")
    return values


def format_date(published: dt.datetime) -> str:
    if published.timestamp() == 0:
        return "unknown"
    try:
        d = published.astimezone(NZ_TZ)
        return d.strftime("%-d %b %Y, %-I:%M %p")
    except Exception:
        return published.isoformat()


def now_utc() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


# --- RSS/Atom parsing ---

def decode_entities(text: str) -> str:
    return html.unescape(text)


def strip_cdata(text: str) -> str:
    m = re.match(r"^\s*<!\[CDATA\[([\s\S]*?)\]\]>\s*$", text)
    return m.group(1) if m else text


def extract_tag(xml: str, tag: str) -> str:
    m = re.search(rf"<{tag}\b[^>]*>([\s\S]*?)</{tag}>", xml, re.IGNORECASE)
    if not m:
        return ""
    return decode_entities(strip_cdata(m.group(1).strip()))


def extract_attr(xml: str, tag: str, attr: str) -> str:
    m = re.search(rf"""<{tag}\b[^>]*?\b{attr}=(?:"([^"]*)"|'([^']*)')""", xml, re.IGNORECASE)
    if not m:
        return ""
    return decode_entities(m.group(1) if m.group(1) is not None else m.group(2))


def extract_atom_link(xml: str) -> str:
    fallback = ""
    for m in re.finditer(r"<link\b([^>]*)/?>", xml, re.IGNORECASE):
        attrs = m.group(1)
        href_m = re.search(r"""\bhref=(?:"([^"]*)"|'([^']*)')""", attrs, re.IGNORECASE)
        if not href_m:
            continue
        href = decode_entities(href_m.group(1) if href_m.group(1) is not None else href_m.group(2)).strip()
        if not href:
            continue
        rel_m = re.search(r"""\brel=(?:"([^"]*)"|'([^']*)')""", attrs, re.IGNORECASE)
        rel = (rel_m.group(1) if rel_m and rel_m.group(1) is not None else (rel_m.group(2) if rel_m else "")).strip().lower()
        if not rel or rel == "alternate":
            return href
        if not fallback:
            fallback = href
    return fallback


def parse_date(raw: str) -> dt.datetime:
    if not raw:
        return dt.datetime.fromtimestamp(0, tz=dt.timezone.utc)
    cleaned = raw.strip()
    # RFC 2822 / RSS dates including named zones such as GMT and UTC
    try:
        parsed = parsedate_to_datetime(cleaned)
        if parsed is not None:
            return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=dt.timezone.utc)
    except Exception:
        pass
    try:
        parsed = dt.datetime.fromisoformat(cleaned.replace("Z", "+00:00"))
        return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=dt.timezone.utc)
    except Exception:
        pass
    # Try Interest.co.nz format: "10th Apr 26, 4:12pm"
    m = re.match(r"(\d+)\w*\s+(\w+)\s+(\d+),\s*(\d+):(\d+)(am|pm)", cleaned, re.IGNORECASE)
    if m:
        day, month, year, hours, minutes, ampm = m.groups()
        full_year = 2000 + int(year) if int(year) < 100 else int(year)
        h = int(hours)
        if ampm.lower() == "pm" and h < 12:
            h += 12
        if ampm.lower() == "am" and h == 12:
            h = 0
        try:
            d = dt.datetime(full_year, dt.datetime.strptime(month, "%b").month, int(day), h, int(minutes),
                            tzinfo=dt.timezone(dt.timedelta(hours=12)))
            return d
        except Exception:
            pass
    return dt.datetime.fromtimestamp(0, tz=dt.timezone.utc)


def strip_html(text: str) -> str:
    return re.sub(r"<[^>]+>", " ", text)


SUMMARY_MAX_CHARS = 280


def content_excerpt(content: str, max_chars: int = SUMMARY_MAX_CHARS) -> str:
    """Short plain-text excerpt from full article HTML (e.g. Atom <content>).

    Uses the first non-empty paragraph (the standfirst on The Spinoff), then
    cuts at a word boundary so the summary stays comparable to RSS descriptions.
    """
    text = ""
    for m in re.finditer(r"<p\b[^>]*>([\s\S]*?)</p>", content, re.IGNORECASE):
        text = " ".join(strip_html(m.group(1)).split())
        if text:
            break
    if not text:
        text = " ".join(strip_html(content).split())
    if len(text) <= max_chars:
        return text
    cut = text[:max_chars].rsplit(" ", 1)[0].rstrip(" ,;:.-")
    return f"{cut or text[:max_chars]}…"


def parse_rss_items(xml: str, feed: dict) -> list[dict]:
    items = []
    for m in re.finditer(r"<item\b[^>]*>([\s\S]*?)</item>", xml, re.IGNORECASE):
        block = m.group(1)
        title = extract_tag(block, "title")
        link = extract_tag(block, "link")
        pub_date = extract_tag(block, "pubDate")
        description = extract_tag(block, "description")
        if title and link:
            items.append({
                "title": strip_html(title).strip(),
                "url": link.strip(),
                "published": parse_date(pub_date),
                "source": feed["name"],
                "sourceId": feed["id"],
                "summary": strip_html(description).strip() or None,
            })
    return items


def parse_atom_items(xml: str, feed: dict) -> list[dict]:
    items = []
    for m in re.finditer(r"<entry\b[^>]*>([\s\S]*?)</entry>", xml, re.IGNORECASE):
        block = m.group(1)
        title = extract_tag(block, "title")
        link = extract_atom_link(block)
        published = extract_tag(block, "published") or extract_tag(block, "updated")
        summary = extract_tag(block, "summary") or content_excerpt(extract_tag(block, "content"))
        if title and link:
            items.append({
                "title": strip_html(title).strip(),
                "url": link.strip(),
                "published": parse_date(published),
                "source": feed["name"],
                "sourceId": feed["id"],
                "summary": strip_html(summary).strip() or None,
            })
    return items


NON_FEED_ERROR = "unexpected non-feed response"
TRUNCATED_FEED_ERROR = "truncated or malformed feed"
_LEADING_JUNK = "\ufeff \t\r\n"
_XML_PREDEFINED = {"amp;", "lt;", "gt;", "quot;", "apos;"}
_NAMED_ENTITY = re.compile(r"&([A-Za-z][A-Za-z0-9]*;)")
_RDF_ROOT = "http://www.w3.org/1999/02/22-rdf-syntax-ns# RDF"
_FEED_END = re.compile(r"</(?:[\w.-]+:)?(?:rss|feed|RDF)\s*>(?:\s|<!--[\s\S]*?-->|<\?[\s\S]*?\?>)*$")
_ITEM_OPEN = re.compile(r"<(item|entry)\b(?![^>]*/>)", re.IGNORECASE)
_ITEM_CLOSE = re.compile(r"</(item|entry)\s*>", re.IGNORECASE)


def _xml_safe_entities(xml: str) -> str:
    """Rewrite HTML named entities (&nbsp;) as numeric references so Expat can
    check well-formedness; feeds routinely use them and the item readers decode them."""
    def replace(m: re.Match) -> str:
        name = m.group(1)
        if name in _XML_PREDEFINED or name not in html.entities.html5:
            return m.group(0)
        return "".join(f"&#{ord(ch)};" for ch in html.entities.html5[name])
    return _NAMED_ENTITY.sub(replace, xml)


def inspect_feed(xml: str) -> tuple[str | None, str | None]:
    """Return (feed kind, error) where kind is "rss" or "atom".

    The kind comes from the document root, not from the configured source format,
    so an RSS source that switches to Atom is still read. A document whose root is
    not rss/RDF/feed is a non-feed (e.g. an HTML maintenance page wrapping RSS).
    A feed root whose document ends before the root closes (cut mid-item, missing
    end tags) is truncated: it must fail closed instead of reading as an empty feed.
    """
    class RootFound(Exception):
        pass

    body = _xml_safe_entities(xml.lstrip(_LEADING_JUNK))
    root = ""

    def start_element(name: str, _attrs: dict) -> None:
        nonlocal root
        if not root:
            root = name
            if not (name.rsplit(" ", 1)[-1].lower() in {"rss", "feed"} or name == _RDF_ROOT):
                raise RootFound

    parser = expat.ParserCreate(namespace_separator=" ")
    parser.StartElementHandler = start_element
    complete = False
    try:
        # Feed everything without the end-of-document flag first: an error here is a
        # mid-document defect (stray "&", bad token). Only the final call checks that
        # every element, including the root, was closed.
        parser.Parse(body, False)
    except RootFound:
        return None, NON_FEED_ERROR
    except expat.ExpatError:
        if not root:
            return None, NON_FEED_ERROR
        # Tolerate a sloppy but complete feed: the root must close at the very end
        # and every item/entry that opens must also close.
        if not _FEED_END.search(body) or len(_ITEM_OPEN.findall(body)) != len(_ITEM_CLOSE.findall(body)):
            return None, TRUNCATED_FEED_ERROR
        complete = True
    if not root:
        return None, NON_FEED_ERROR
    if not complete:
        try:
            parser.Parse("", True)
        except expat.ExpatError:
            return None, TRUNCATED_FEED_ERROR
    return ("atom" if root.rsplit(" ", 1)[-1].lower() == "feed" else "rss"), None


def _has_feed_root(xml: str) -> bool:
    return inspect_feed(xml)[1] is None


def _failed(feed: dict, error: str, kind: str, start: float) -> dict:
    return {"feed": feed, "items": [], "ok": False, "error": error, "errorKind": kind,
            "durationMs": round((time.monotonic() - start) * 1000)}


def fetch_feed(feed: dict) -> dict:
    start = time.monotonic()
    try:
        xml = nzfetch.fetch_text(
            feed["url"],
            timeout=DEFAULT_TIMEOUT,
            accept="application/rss+xml,application/atom+xml,application/xml,text/xml,*/*",
        )
    except nzfetch.Blocked as e:
        return _failed(feed, f"blocked: {e}", "blocked", start)
    except nzfetch.FetchError as e:
        return _failed(feed, str(e), "transport", start)
    except Exception as err:  # noqa: BLE001 - unexpected fetch failure is still a transport failure
        return _failed(feed, f"network error: {err}", "transport", start)
    try:
        kind, error = inspect_feed(xml)
        if error:
            return _failed(feed, error, "schema", start)
        items = parse_atom_items(xml, feed) if kind == "atom" else parse_rss_items(xml, feed)
    except Exception as err:  # noqa: BLE001 - a parser crash means the source shape changed
        return _failed(feed, f"parser failure: {err}", "schema", start)
    duration_ms = round((time.monotonic() - start) * 1000)
    return {"feed": feed, "items": items, "ok": True, "error": None, "durationMs": duration_ms}


EXIT_FOR_ERROR_KIND = {"schema": 6, "transport": 5, "blocked": 4}


def failure_exit_code(results: list[dict]) -> int:
    """6 schema, 4 blocked when every failure agrees; otherwise 5 transport."""
    kinds = {r.get("errorKind", "transport") for r in results if not r["ok"]}
    return EXIT_FOR_ERROR_KIND[kinds.pop()] if len(kinds) == 1 else 5


def fetch_feeds(feed_ids: list[str] | None = None) -> list[dict]:
    selected = [FEED_BY_ID[fid] for fid in (feed_ids or PRIMARY_FEED_IDS) if fid in FEED_BY_ID]
    results = []
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = {pool.submit(fetch_feed, feed): feed for feed in selected}
        for future in as_completed(futures):
            results.append(future.result())
    # Maintain stable order matching selected
    order = {f["id"]: i for i, f in enumerate(selected)}
    results.sort(key=lambda r: order.get(r["feed"]["id"], 999))
    return results


def deduplicate_items(items: list[dict]) -> list[dict]:
    seen: dict[str, dict] = {}
    for item in items:
        key = re.sub(r"[^a-z0-9]+", " ", item["title"].lower()).strip()
        existing = seen.get(key)
        if not existing or item["published"] > existing["published"]:
            seen[key] = item
    return list(seen.values())


def sort_by_date(items: list[dict]) -> list[dict]:
    return sorted(items, key=lambda i: i["published"], reverse=True)


def collect_items(results: list[dict]) -> list[dict]:
    all_items = [item for r in results for item in r["items"]]
    return sort_by_date(deduplicate_items(all_items))


def normalise_search_text(text: str) -> str:
    """Legacy ASCII normalisation, used only by --substring matching."""
    text = re.sub(r"<[^>]+>", " ", text)
    text = text.lower()
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return text.strip()


# Single letters joined by dots ("A.I.", "U.S.A") collapse to one word.
_DOTTED_ACRONYM = re.compile(r"\b(?:[^\W\d_]\.)+[^\W\d_]\b\.?")


@functools.lru_cache(maxsize=1)
def word_pattern() -> re.Pattern:
    """A word is a letter or digit, then letters, digits or combining marks.

    Python's \\w omits combining marks, which would split Indic words at their
    vowel signs. The mark ranges are read once from unicodedata (BMP, ~10 ms).
    """
    ranges, start = [], None
    for code in range(0x10001):
        is_mark = code < 0x10000 and unicodedata.category(chr(code)).startswith("M")
        if is_mark and start is None:
            start = code
        elif not is_mark and start is not None:
            ranges.append(f"\\u{start:04x}-\\u{code - 1:04x}")
            start = None
    return re.compile(rf"[^\W_](?:[^\W_]|[{''.join(ranges)}])*")


# Combining diacritics that follow a Latin letter after NFKD ("ā" -> "a" + U+0304).
_LATIN_DIACRITICS = re.compile(r"(?<=[A-Za-z\u00c0-\u024f\u1e00-\u1eff])[\u0300-\u036f]+")


def fold_latin_accents(text: str) -> str:
    """Drop combining marks on Latin letters only; other scripts keep theirs."""
    return _LATIN_DIACRITICS.sub("", text)


def word_tokens(text: str) -> list[str]:
    """Split text into case- and accent-folded Unicode words.

    Hyphens, apostrophes and other punctuation separate words, so "AI-driven"
    holds the word "ai" and "co-op" is the two-word phrase "co op". Macrons and
    other accents fold away, so "Māori" and "Maori" are the same word.
    """
    text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    text = fold_latin_accents(unicodedata.normalize("NFKD", text))
    text = _DOTTED_ACRONYM.sub(lambda m: m.group(0).replace(".", ""), text.casefold())
    return word_pattern().findall(text)


def search_index(item: dict, substring: bool = False) -> dict:
    """Build the per-item search text once; reused by keyword and exclude checks."""
    raw = f"{item['title']} {item.get('summary') or ''}"
    if substring:
        return {"legacy": normalise_search_text(raw)}
    tokens = word_tokens(raw)
    return {"words": " " + " ".join(tokens) + " ", "wordSet": frozenset(tokens)}


def has_phrase(index: dict, phrase: list[str]) -> bool:
    return f" {' '.join(phrase)} " in index["words"]


def matches_keyword(
    item: dict,
    keyword: str,
    exact: bool = False,
    contains_all: bool = False,
    substring: bool = False,
    index: dict | None = None,
) -> bool:
    if substring and not exact:
        index = index or search_index(item, substring=True)
        kw = normalise_search_text(keyword)
        if not kw:
            return True
        if contains_all:
            return all(t in index["legacy"] for t in kw.split())
        return kw in index["legacy"]
    terms = word_tokens(keyword)
    if not terms:
        return True
    index = index or search_index(item)
    if contains_all:
        return index["wordSet"].issuperset(terms)
    # Default and --exact: the whole query as a run of complete words.
    return has_phrase(index, terms)


def within_since_window(item: dict, since_hours: float | None, since_date: str | None) -> bool:
    if since_hours is None and not since_date:
        return True
    ts = item["published"].timestamp()
    if ts == 0:
        return False
    if since_hours is not None:
        cutoff = time.time() - since_hours * 3600
        return ts >= cutoff
    if since_date:
        try:
            cutoff = dt.datetime.fromisoformat(since_date).timestamp()
            return ts >= cutoff
        except Exception:
            pass
    return True


@functools.lru_cache(maxsize=256)
def exclude_pattern(term: str) -> re.Pattern | None:
    """Whole-word phrase for --exclude; each word may take a plural -s/-es.

    So "sport" drops "sports" and "bus" drops "buses", but "sport" keeps
    "transport" and "sportsman".
    """
    words = word_tokens(term)
    if not words:
        return None
    return re.compile(" " + " ".join(re.escape(w) + "(?:e?s)?" for w in words) + " ")


def passes_exclude(item: dict, exclude: list[str], substring: bool = False, index: dict | None = None) -> bool:
    if not exclude:
        return True
    index = index or search_index(item, substring=substring)
    for term in exclude:
        if substring:
            kw = normalise_search_text(term)
            if kw and kw in index["legacy"]:
                return False
        else:
            pattern = exclude_pattern(term)
            if pattern and pattern.search(index["words"]):
                return False
    return True


def apply_search_filters(
    items: list[dict],
    keyword: str,
    since_hours: float | None = None,
    since_date: str | None = None,
    exact: bool = False,
    contains_all: bool = False,
    exclude: list[str] | None = None,
    substring: bool = False,
) -> list[dict]:
    exclude = exclude or []
    substring = substring and not exact  # --exact is always a whole-word phrase
    matched = []
    for item in items:
        if not within_since_window(item, since_hours, since_date):
            continue
        index = search_index(item, substring=substring)
        if passes_exclude(item, exclude, substring=substring, index=index) and matches_keyword(
            item, keyword, exact=exact, contains_all=contains_all, substring=substring, index=index
        ):
            matched.append(item)
    return matched


def resolve_feed(name: str) -> dict | None:
    lower = name.lower()
    exact = next((f for f in FEEDS if f["id"] == lower or f["name"].lower() == lower), None)
    if exact:
        return exact
    partial = [f for f in FEEDS if f["id"].startswith(lower) or lower in f["name"].lower()]
    return partial[0] if len(partial) == 1 else None


def resolve_sources(raw_sources: list[str] | None) -> list[dict]:
    if not raw_sources:
        return [f for f in FEEDS if f["id"] in PRIMARY_FEED_IDS]
    resolved = []
    for raw in raw_sources:
        feed = resolve_feed(raw)
        if not feed:
            die(f'Unknown source: "{raw}". Run "nz-news sources" to see available sources.')
        if not any(f["id"] == feed["id"] for f in resolved):
            resolved.append(feed)
    return resolved


def render_items(items: list[dict], limit: int) -> str:
    lines = []
    for i, item in enumerate(items[:limit], 1):
        lines.append(f"{i}. {item['title']}")
        lines.append(f"   {item['source']} · {format_date(item['published'])}")
        lines.append(f"   {item['url']}")
    return "\n".join(lines)


def feed_errors(results: list[dict]) -> str:
    failed = [r for r in results if not r["ok"]]
    if not failed:
        return ""
    return "\nFailed feeds: " + ", ".join(f"{r['feed']['name']} ({r['error']})" for r in failed)


def items_to_json(items: list[dict]) -> list[dict]:
    return [
        {
            "title": item["title"],
            "url": item["url"],
            "published": item["published"].isoformat(),
            "source": item["source"],
            "sourceId": item["sourceId"],
            "summary": item.get("summary"),
        }
        for item in items
    ]


def emit(data: Any, as_json: bool, render_fn) -> None:
    if as_json:
        print(json.dumps(data, indent=2, ensure_ascii=False, default=str, allow_nan=False))
    else:
        print(render_fn())


# --- Commands ---

def _fail_if_all_feeds_failed(results: list[dict]) -> None:
    if results and not any(r["ok"] for r in results):
        details = "; ".join(f"{r['feed']['name']}: {r['error']}" for r in results)
        die(f"All queried feeds failed ({details})", failure_exit_code(results))


def cmd_headlines(args: argparse.Namespace) -> None:
    limit = args.limit or 10
    results = fetch_feeds()
    _fail_if_all_feeds_failed(results)
    items = collect_items(results)
    shown = items[:limit]

    output = {
        "fetchedAt": now_utc(),
        "sourcesQueried": len(results),
        "sourcesOk": sum(1 for r in results if r["ok"]),
        "totalItems": len(items),
        "returnedCount": len(shown),
        "items": items_to_json(shown),
        "errors": [{"source": r["feed"]["name"], "error": r["error"]} for r in results if not r["ok"]],
    }

    def render() -> str:
        lines = [f"NZ Headlines -- {len(shown)} of {len(items)} stories from {output['sourcesOk']} sources", ""]
        lines.append(render_items(items, limit))
        lines.append(feed_errors(results))
        return "\n".join(lines)

    emit(output, args.json, render)


def cmd_source(args: argparse.Namespace) -> None:
    feed = resolve_feed(args.name)
    if not feed:
        die(f'Unknown source: "{args.name}". Run "nz-news sources" to see available sources.')
    limit = args.limit or 10
    result = fetch_feed(feed)
    if not result["ok"]:
        code = failure_exit_code([result])
        if code == 6:
            die(f"source schema changed: {feed['name']} returned {result['error']}", code)
        die(f"Failed to fetch {feed['name']}: {result['error']}", code)
    items = sort_by_date(result["items"])[:limit]

    output = {
        "fetchedAt": now_utc(),
        "source": feed["name"],
        "sourceId": feed["id"],
        "totalItems": len(result["items"]),
        "returnedCount": len(items),
        "items": items_to_json(items),
    }

    def render() -> str:
        lines = [f"{feed['name']} -- {len(items)} of {len(result['items'])} stories", ""]
        lines.append(render_items(items, limit))
        return "\n".join(lines)

    emit(output, args.json, render)


def cmd_search(args: argparse.Namespace) -> None:
    # Validate flags
    if getattr(args, "contains_all", False) and getattr(args, "exact", False):
        die("Use either --contains-all or --exact, not both.")
    if getattr(args, "substring", False) and getattr(args, "exact", False):
        die("Use either --substring or --exact, not both.")
    if getattr(args, "since_hours", None) is not None and getattr(args, "since_date", None):
        die("Use either --since-hours or --since-date, not both.")

    keyword_parts = getattr(args, "keyword_parts", []) or []
    keyword_flag = getattr(args, "keyword", None) or ""
    positional_kw = " ".join(keyword_parts).strip()

    if positional_kw and keyword_flag:
        die("Use either a positional search term or --keyword, not both.")
    keyword = positional_kw or keyword_flag
    if not keyword:
        die('A search keyword is required. Try "nz-news search cyclone" or "nz-news search --keyword cyclone".')

    feeds = resolve_sources(getattr(args, "source", None))
    limit = args.limit or 10
    feed_ids = [f["id"] for f in feeds]

    results = fetch_feeds(feed_ids)
    _fail_if_all_feeds_failed(results)
    all_items = collect_items(results)
    filtered = apply_search_filters(
        all_items,
        keyword=keyword,
        since_hours=getattr(args, "since_hours", None),
        since_date=getattr(args, "since_date", None),
        exact=bool(getattr(args, "exact", False)),
        contains_all=bool(getattr(args, "contains_all", False)),
        exclude=getattr(args, "exclude", None) or [],
        substring=bool(getattr(args, "substring", False)),
    )
    shown = filtered[:limit]

    exact = bool(getattr(args, "exact", False))
    contains_all = bool(getattr(args, "contains_all", False))
    substring = bool(getattr(args, "substring", False))
    match_mode = "exact" if exact else "contains-all" if contains_all else "substring" if substring else "phrase"

    output = {
        "fetchedAt": now_utc(),
        "keyword": keyword,
        "matchMode": match_mode,
        "wordMatch": not substring,
        "sourcesQueried": len(results),
        "sourcesOk": sum(1 for r in results if r["ok"]),
        "filters": {
            "sourceIds": feed_ids,
            "sinceHours": getattr(args, "since_hours", None),
            "sinceDate": getattr(args, "since_date", None),
            "exclude": getattr(args, "exclude", None) or [],
            "limit": limit,
        },
        "totalMatching": len(filtered),
        "returnedCount": len(shown),
        "items": items_to_json(shown),
        "errors": [{"source": r["feed"]["name"], "error": r["error"]} for r in results if not r["ok"]],
    }

    def render() -> str:
        lines = [f'NZ News search: "{keyword}" -- {len(filtered)} matching stories']
        if len(feeds) != len([f for f in FEEDS if f["id"] in PRIMARY_FEED_IDS]):
            lines.append(f"Sources: {', '.join(f['id'] for f in feeds)}")
        since_hours = getattr(args, "since_hours", None)
        since_date = getattr(args, "since_date", None)
        if since_hours is not None:
            lines.append(f"Since: last {since_hours} hour{'s' if since_hours != 1 else ''}")
        if since_date:
            lines.append(f"Since date: {since_date}")
        if contains_all:
            lines.append("Match mode: all search terms must appear")
        if exact:
            lines.append("Match mode: exact phrase")
        if substring:
            lines.append("Match mode: substring (parts of words also match)")
        excl = getattr(args, "exclude", None) or []
        if excl:
            lines.append(f"Exclude: {', '.join(excl)}")
        lines.append("")
        if not shown:
            lines.append("No stories matched those filters.")
        else:
            lines.append(render_items(filtered, limit))
        lines.append(feed_errors(results))
        return "\n".join(lines)

    emit(output, args.json, render)


def cmd_sources(args: argparse.Namespace) -> None:
    results = []
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = {pool.submit(fetch_feed, feed): feed for feed in FEEDS}
        for future in as_completed(futures):
            results.append(future.result())
    results.sort(key=lambda r: next((i for i, f in enumerate(FEEDS) if f["id"] == r["feed"]["id"]), 999))

    source_list = [
        {
            "id": r["feed"]["id"],
            "name": r["feed"]["name"],
            "url": r["feed"]["url"],
            "format": r["feed"].get("format"),
            "category": r["feed"].get("category"),
            "primary": r["feed"]["id"] in PRIMARY_FEED_IDS,
            "status": "ok" if r["ok"] else "error",
            "itemCount": len(r["items"]),
            "error": r["error"],
            "durationMs": r["durationMs"],
        }
        for r in results
    ]

    output = {
        "fetchedAt": now_utc(),
        "totalSources": len(source_list),
        "working": sum(1 for s in source_list if s["status"] == "ok"),
        "failed": sum(1 for s in source_list if s["status"] == "error"),
        "sources": source_list,
    }

    def render() -> str:
        lines = [f"NZ News Sources -- {output['working']}/{output['totalSources']} working", ""]
        for s in source_list:
            if s["status"] == "ok":
                status = f"ok {s['itemCount']} items"
            else:
                status = f"ERROR {s['error']}"
            primary = "" if s["primary"] else " (category feed)"
            lines.append(f"  {s['id']:<18} {s['name']:<20} {status}{primary}")
        return "\n".join(lines)

    emit(output, args.json, render)


def cmd_summary(args: argparse.Namespace) -> None:
    results = fetch_feeds()
    _fail_if_all_feeds_failed(results)
    items = collect_items(results)
    top5 = items[:5]
    ok_sources = [r for r in results if r["ok"]]

    output = {
        "fetchedAt": now_utc(),
        "sourcesQueried": len(results),
        "sourcesOk": len(ok_sources),
        "totalStories": len(items),
        "top5": items_to_json(top5),
        "errors": [{"source": r["feed"]["name"], "error": r["error"]} for r in results if not r["ok"]],
    }

    def render() -> str:
        lines = [
            f"NZ News Summary -- {len(items)} stories from {len(ok_sources)} sources",
            "",
            "Top 5 headlines:",
        ]
        for i, item in enumerate(top5, 1):
            lines.append(f"  {i}. {item['title']} ({item['source']})")
        lines.append(feed_errors(results))
        return "\n".join(lines)

    emit(output, args.json, render)


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        description="Aggregate RSS feeds from New Zealand news websites."
    )
    sub = ap.add_subparsers(dest="command", required=True)

    sp = sub.add_parser("headlines", help="top headlines across all primary sources, deduplicated and sorted by date")
    sp.add_argument("--limit", type=positive_int, default=10, help="number of items to show (default 10)")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_headlines)

    sp = sub.add_parser("source", help="news from a specific source")
    sp.add_argument("name", help="source ID or name (e.g. rnz, herald, stuff)")
    sp.add_argument("--limit", type=positive_int, default=10, help="number of items to show (default 10)")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_source)

    sp = sub.add_parser("search", help="search headlines and summaries across NZ sources")
    sp.add_argument("keyword_parts", nargs="*", metavar="keyword",
                    help="search term (positional)")
    sp.add_argument("--keyword", help="search phrase (flag form)")
    sp.add_argument("--source", type=parse_csv_list, metavar="IDS",
                    help="comma-separated source IDs or names, e.g. rnz,herald")
    sp.add_argument("--since-hours", type=positive_number, dest="since_hours",
                    help="only include stories from the last N hours")
    sp.add_argument("--since-date", type=parse_since_date, dest="since_date",
                    help="only include stories on or after this ISO date")
    sp.add_argument("--contains-all", action="store_true", dest="contains_all",
                    help="require every search term to appear (multi-word searches)")
    sp.add_argument("--exact", action="store_true",
                    help="match the exact phrase")
    sp.add_argument("--exclude", type=parse_csv_list,
                    help="comma-separated terms to exclude from title or summary")
    sp.add_argument("--substring", action="store_true",
                    help="legacy matching: terms may match inside longer words (AI matches 'against')")
    sp.add_argument("--limit", type=positive_int, default=10, help="number of items to show (default 10)")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_search)

    # topic is an alias for search
    sp2 = sub.add_parser("topic", help="alias for search")
    sp2.add_argument("keyword_parts", nargs="*", metavar="keyword")
    sp2.add_argument("--keyword")
    sp2.add_argument("--source", type=parse_csv_list, metavar="IDS")
    sp2.add_argument("--since-hours", type=positive_number, dest="since_hours")
    sp2.add_argument("--since-date", type=parse_since_date, dest="since_date")
    sp2.add_argument("--contains-all", action="store_true", dest="contains_all")
    sp2.add_argument("--exact", action="store_true")
    sp2.add_argument("--exclude", type=parse_csv_list)
    sp2.add_argument("--substring", action="store_true")
    sp2.add_argument("--limit", type=positive_int, default=10)
    sp2.add_argument("--json", action="store_true")
    sp2.set_defaults(func=cmd_search)

    sp = sub.add_parser("sources", help="list all available news sources with a live status check")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_sources)

    sp = sub.add_parser("summary", help="brief summary: story count, source count, and top 5 headlines")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_summary)

    from interview_episodes import add_parser
    add_parser(sub)
    return ap


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args) or 0


if __name__ == "__main__":
    raise SystemExit(main())
