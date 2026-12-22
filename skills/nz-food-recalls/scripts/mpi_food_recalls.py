"""Parsers for MPI's recalled-food list and detail pages."""
from __future__ import annotations

import html
import re
from urllib.parse import urljoin


_STRIP_BLOCKS_RE = re.compile(r"(?is)<(script|style|noscript|svg)\b[^>]*>.*?</\1\s*>")
_UNCLOSED_SCRIPT_RE = re.compile(r"(?is)<(script|style|noscript|svg)\b[^>]*>.*$")
_CHROME_RE = re.compile(r"(?is)<(footer|nav|aside)\b[^>]*>.*?</\1\s*>")
_MAIN_RE = re.compile(r"(?is)<main\b[^>]*>(.*?)</main\s*>")


def clean(value: str) -> str:
    text = _STRIP_BLOCKS_RE.sub(" ", value)
    text = _UNCLOSED_SCRIPT_RE.sub(" ", text)
    text = re.sub(r"(?is)<!--.*?-->", " ", text)
    text = re.sub(r"(?is)<[^>]+>", " ", text)
    text = html.unescape(text)
    return " ".join(text.split())


def _content_scope(text: str) -> str:
    main_match = _MAIN_RE.search(text)
    scoped = main_match.group(1) if main_match else text
    scoped = _STRIP_BLOCKS_RE.sub(" ", scoped)
    scoped = _CHROME_RE.sub(" ", scoped)
    scoped = re.sub(r"(?is)<!--.*?-->", " ", scoped)
    return scoped


def parse_list(text: str, base: str, retrieved_at: str) -> list[dict[str, object]]:
    scoped = _content_scope(text)
    rows: list[dict[str, object]] = []
    all_h2 = list(re.finditer(r"(?is)<h2\b[^>]*>(.*?)</h2>", scoped))
    for index, heading in enumerate(all_h2):
        year_match = re.fullmatch(r"\s*(20\d{2})\s+recalls\s*", clean(heading.group(1)), re.I)
        if not year_match:
            continue
        end = all_h2[index + 1].start() if index + 1 < len(all_h2) else len(scoped)
        block = scoped[heading.end() : end]
        for href, title_html in re.findall(
            r'<a\b[^>]*\bhref\s*=\s*["\']([^"\']*recalled-food-products/[^"\']+)["\'][^>]*>(.*?)</a>',
            block,
            re.S | re.I,
        ):
            clean_href = html.unescape(href).strip()
            title = clean(title_html)
            if title and clean_href:
                rows.append({
                    "id": clean_href.rstrip("/").split("/")[-1],
                    "title": title,
                    "year": int(year_match.group(1)),
                    "status": "published",
                    "active": None,
                    "source_url": urljoin(base, clean_href),
                    "retrieved_at": retrieved_at,
                })
    if not rows and not re.search(r"no recalls", scoped, re.I):
        raise ValueError("MPI recalled-food list contained no recognisable yearly recall links")
    return rows


def _sections(text: str) -> dict[str, str]:
    scoped = _content_scope(text)
    matches = list(re.finditer(r"(?is)<h[23]\b[^>]*>(.*?)</h[23]>", scoped))
    result: dict[str, str] = {}
    for index, match in enumerate(matches):
        name = clean(match.group(1)).casefold()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(scoped)
        value = clean(scoped[match.end() : end])
        if name and value:
            result[name] = value
    return result


def _first(sections: dict[str, str], *names: str) -> str | None:
    for candidate in names:
        for heading, value in sections.items():
            if candidate in heading:
                return value
    return None


_NOTICE_HEADINGS = (
    "who to contact",
    "consumer advice",
    "what to do if you bought",
    "product information",
    "reason for the recall",
)


def parse_detail(text: str, source: str, retrieved_at: str) -> dict[str, object]:
    scoped = _content_scope(text)
    heading = re.search(r"(?is)<h1\b[^>]*>(.*?)</h1>", scoped)
    if not heading:
        raise ValueError("MPI recall detail missing title")
    sections = _sections(scoped)
    # Every live notice sampled in December 2026 has "Who to contact" and either
    # "Consumer advice" or "What to do if you bought the product". A page with
    # none of these is a holding, maintenance or error page served with HTTP 200.
    if _first(sections, *_NOTICE_HEADINGS) is None:
        raise ValueError("MPI page has no recall notice sections, so it is not a recall notice")
    plain = clean(scoped)
    reviewed = re.search(r"Last reviewed:\s*(\d{1,2}[./ -](?:\d{1,2}|[A-Za-z]+)[./ -]\d{4})", plain, re.I)
    if re.search(r"(?:recall|notice) (?:is |has been )?(?:closed|ended|withdrawn|no longer active)", plain, re.I):
        status, active = "closed", False
    elif re.search(r"(?:active|current) recall", plain, re.I):
        status, active = "active", True
    else:
        status, active = "published", None
    title = clean(heading.group(1))
    product_information = _first(sections, "product information", "affected product")
    hazard = _first(sections, "reason for the recall", "food safety risk", "hazard") or title
    return {
        "id": source.rstrip("/").split("/")[-1],
        "title": title,
        "updated": reviewed.group(1) if reviewed else None,
        "status": status,
        "active": active,
        "product_information": product_information,
        "package_and_batch": _first(sections, "batch", "date marking", "package size"),
        "allergen_or_hazard": hazard,
        "distribution": _first(sections, "where the products were sold", "where the product was sold", "distribution"),
        "consumer_action": _first(sections, "what to do if you bought", "consumer action"),
        "contact": _first(sections, "who to contact", "contact"),
        "source_url": source,
        "retrieved_at": retrieved_at,
    }
