"""Parsers for MPI's recalled-food list and detail pages."""
from __future__ import annotations

import html
import re
from urllib.parse import unquote, urljoin, urlsplit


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


# A notice says who recalled something: "7 June 2016: X is recalling ...",
# "Recalled on 9 June 2026 by X", "18 February 2020: This recall has been extended ...".
_RECALL_STATEMENT_RE = re.compile(
    r"\b(?:is|are) recalling \w|^recalled on \d{1,2} \w+ 20\d{2} by \w"
    r"|\bthis recall has been (?:updated|extended|expanded)\b",
    re.I,
)
_DATE_RE = re.compile(r"\b\d{1,2} ?[A-Z][a-z]{2,8} 20\d{2}\b")
# Row labels in the "Product identification" table used until 2025.
_PRODUCT_LABELS = (
    "product type", "name of product", "batch", "date marking", "package size", "packaging description", "distribution",
)
_PRODUCT_MARK_RE = re.compile(r"\baffected by (?:this|the) recall\b", re.I)


def _require_notice(text: str, scoped: str, sections: dict[str, str], source: str) -> None:
    """Raise unless the page proves it is the recall notice at *source*.

    A maintenance, error or other page can arrive with HTTP 200 and any heading,
    so ask for what only a notice has, never for the absence of maintenance
    words. All 89 live notices read in December 2026, from 2016 to 2026, have
    all four of these.
    """
    canonical = re.search(r'(?i)<link\b[^>]*\brel="canonical"[^>]*\bhref="([^"]+)"', text)
    parts = [unquote(part).casefold() for part in urlsplit(canonical.group(1)).path.split("/")] if canonical else []
    wanted = unquote(urlsplit(source).path).rstrip("/").split("/")[-1].casefold()
    if parts[-2:] != ["recalled-food-products", wanted]:
        named = f"names itself {html.unescape(canonical.group(1))}" if canonical else "does not name itself"
        raise ValueError(f"MPI page {named}, not the recall notice asked for ({wanted})")
    intro = re.search(r'(?is)<div\b[^>]*\bclass="[^"]*\bstrapline-intro\b[^"]*"[^>]*>(.*?)</div>', scoped)
    statement = clean(intro.group(1)) if intro else ""
    if not (_DATE_RE.search(statement) and _RECALL_STATEMENT_RE.search(statement)):
        raise ValueError("MPI page has no dated recall statement, so it is not a recall notice")
    first_cells = [
        clean(cell).casefold() for cell in re.findall(r"(?is)<tr\b[^>]*>\s*<t[dh]\b[^>]*>(.*?)</t[dh]>", scoped)
    ]
    labels = sum(any(cell.startswith(label) for cell in first_cells) for label in _PRODUCT_LABELS)
    if labels < 2 and not _PRODUCT_MARK_RE.search(_first(sections, "product information") or ""):
        raise ValueError("MPI page does not identify a recalled product, so it is not a recall notice")
    if not _first(sections, "consumer advice", "what to do if you bought"):
        raise ValueError("MPI page has no consumer advice, so it is not a recall notice")


def parse_detail(text: str, source: str, retrieved_at: str) -> dict[str, object]:
    scoped = _content_scope(text)
    heading = re.search(r"(?is)<h1\b[^>]*>(.*?)</h1>", scoped)
    if not heading:
        raise ValueError("MPI recall detail missing title")
    sections = _sections(scoped)
    _require_notice(text, scoped, sections, source)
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
        "consumer_action": _first(sections, "what to do if you bought", "consumer action", "consumer advice"),
        "contact": _first(sections, "who to contact", "contact"),
        "source_url": source,
        "retrieved_at": retrieved_at,
    }
