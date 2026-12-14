"""Parsers for the official New Zealand Gazette search and notice pages."""

from __future__ import annotations

import re
from datetime import date
from html import unescape
from html.parser import HTMLParser
from urllib.parse import parse_qs, urljoin, urlparse

ALLOWED_HOSTS = frozenset({"gazette.govt.nz"})
NOTICE_URL_PREFIX = "https://gazette.govt.nz/notice/id/"
NOTICE_ID_RE = re.compile(r"^[0-9]{4}-[a-zA-Z]{2,4}[0-9]+$")
MONTHS = {
    "jan": 1,
    "feb": 2,
    "mar": 3,
    "apr": 4,
    "may": 5,
    "jun": 6,
    "jul": 7,
    "aug": 8,
    "sep": 9,
    "oct": 10,
    "nov": 11,
    "dec": 12,
}


class _BalancedDivExtractor(HTMLParser):
    """Extract the inner HTML of the first <div> containing all required CSS classes."""

    def __init__(self, html: str, required_classes: frozenset[str]) -> None:
        super().__init__(convert_charrefs=False)
        self._html = html
        self._required = required_classes
        self._line_offsets = [0]
        pos = -1
        while True:
            pos = html.find("\n", pos + 1)
            if pos == -1:
                break
            self._line_offsets.append(pos + 1)
        self._depth = 0
        self._inner_start: int | None = None
        self.inner_html: str | None = None

    def _index(self) -> int:
        line, col = self.getpos()
        return self._line_offsets[line - 1] + col

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self.inner_html is not None or tag.lower() != "div":
            return
        if self._depth > 0:
            self._depth += 1
            return
        class_value = next((val for name, val in attrs if name.lower() == "class" and val), "")
        classes = {token.lower() for token in class_value.split()}
        if self._required.issubset(classes):
            start_tag = self.get_starttag_text() or ""
            self._inner_start = self._index() + len(start_tag)
            self._depth = 1

    def handle_endtag(self, tag: str) -> None:
        if self.inner_html is not None or self._depth == 0 or tag.lower() != "div":
            return
        self._depth -= 1
        if self._depth == 0 and self._inner_start is not None:
            self.inner_html = self._html[self._inner_start : self._index()]


class _LinkCollector(HTMLParser):
    """Collect anchor attributes and visible text for pagination link discovery."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[tuple[dict[str, str], str]] = []
        self._current_attrs: dict[str, str] | None = None
        self._text_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() == "a":
            self._current_attrs = {k.lower(): (v or "") for k, v in attrs}
            self._text_parts = []

    def handle_data(self, data: str) -> None:
        if self._current_attrs is not None:
            self._text_parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "a" and self._current_attrs is not None:
            text = " ".join("".join(self._text_parts).split())
            self.links.append((self._current_attrs, text))
            self._current_attrs = None
            self._text_parts = []


def _extract_div_inner_html(html: str, required_classes: frozenset[str]) -> str | None:
    extractor = _BalancedDivExtractor(html, required_classes)
    extractor.feed(html)
    extractor.close()
    return extractor.inner_html


def normalize_notice_id(raw: str) -> str:
    """Validate and canonicalise a Gazette notice identifier or official notice URL."""
    if not isinstance(raw, str) or not raw:
        raise LookupError("invalid Gazette notice identifier; expected YYYY-xx1234")
    if raw.startswith(NOTICE_URL_PREFIX):
        ident = raw[len(NOTICE_URL_PREFIX) :]
        if ident.endswith("/"):
            ident = ident[:-1]
    else:
        ident = raw
    if not NOTICE_ID_RE.fullmatch(ident):
        raise LookupError("invalid Gazette notice identifier; expected YYYY-xx1234")
    return ident.lower()


def _text(value: str) -> str:
    value = re.sub(r"<!--.*?-->", " ", value, flags=re.S)
    value = re.sub(r"<(?:script|style)\b.*?</(?:script|style)>", " ", value, flags=re.I | re.S)
    value = re.sub(r"<br\s*/?>", "\n", value, flags=re.I)
    value = re.sub(r"<[^>]+>", " ", value)
    return " ".join(unescape(value).split())


def _title(value: str) -> str:
    """Use the visible title span, excluding commented previews and controls."""
    cleaned = re.sub(r"<!--.*?-->", " ", value, flags=re.S)
    span = re.search(r"<span\b[^>]*>(.*?)</span>", cleaned, flags=re.I | re.S)
    return _text(span.group(1) if span else cleaned).removesuffix("-->").strip()


def _date(value: str) -> str | None:
    spans = [_text(part) for part in re.findall(r"<span\b[^>]*>(.*?)</span>", value, flags=re.I | re.S)]
    parts = [part for part in spans if part]
    if len(parts) != 3:
        return None
    day_text, month_text, year_text = parts
    if not (re.fullmatch(r"[0-9]{1,2}", day_text) and re.fullmatch(r"[0-9]{4}", year_text)):
        return None
    month = MONTHS.get(month_text.casefold())
    if month is None:
        return None
    try:
        return date(int(year_text), month, int(day_text)).isoformat()
    except ValueError:
        return None


def next_search_url(
    html: str,
    current_url: str,
    *,
    allowed_hosts: set[str] | frozenset[str] = ALLOWED_HOSTS,
) -> str | None:
    """Return the next-page URL from a Gazette search page, if present and allowed."""
    collector = _LinkCollector()
    collector.feed(html)
    collector.close()

    current_parsed = urlparse(current_url)
    current_path = current_parsed.path.rstrip("/")
    allowed = {host.lower() for host in allowed_hosts}

    def resolve_allowed(href: str) -> str | None:
        raw_href = href.strip()
        if not raw_href or raw_href.startswith("#") or raw_href.lower().startswith("javascript:"):
            return None
        resolved = urljoin(current_url, raw_href)
        parsed = urlparse(resolved)
        if parsed.scheme != "https" or (parsed.hostname or "").lower() not in allowed:
            return None
        if parsed.path.rstrip("/") != current_path:
            return None
        cleaned = parsed._replace(fragment="").geturl()
        if cleaned == current_url:
            return None
        return cleaned

    for attrs, text in collector.links:
        if attrs.get("aria-disabled", "").lower() == "true":
            continue
        classes = set(attrs.get("class", "").lower().split())
        if "disabled" in classes:
            continue
        resolved = resolve_allowed(attrs.get("href", ""))
        if not resolved:
            continue
        rels = set(attrs.get("rel", "").lower().split())
        aria_label = attrs.get("aria-label", "")
        if (
            "next" in rels
            or "next" in classes
            or re.search(r"\bnext\b", aria_label, flags=re.I)
            or re.fullmatch(r"next(?:\s+page)?(?:\s*[»›>→])?", text, flags=re.I)
        ):
            return resolved

    cur_qs = parse_qs(current_parsed.query)
    cur_start = int(cur_qs["start"][0]) if "start" in cur_qs and cur_qs["start"][0].isdigit() else 0
    cur_page = int(cur_qs["page"][0]) if "page" in cur_qs and cur_qs["page"][0].isdigit() else 1
    start_candidates: list[tuple[int, str]] = []
    page_candidates: list[str] = []
    for attrs, _text_val in collector.links:
        if attrs.get("aria-disabled", "").lower() == "true":
            continue
        if "disabled" in attrs.get("class", "").lower().split():
            continue
        resolved = resolve_allowed(attrs.get("href", ""))
        if not resolved:
            continue
        qs = parse_qs(urlparse(resolved).query)
        if "start" in qs and qs["start"][0].isdigit():
            start_val = int(qs["start"][0])
            if start_val > cur_start:
                start_candidates.append((start_val, resolved))
        elif "page" in qs and qs["page"][0].isdigit():
            if int(qs["page"][0]) == cur_page + 1:
                page_candidates.append(resolved)

    if start_candidates:
        return min(start_candidates, key=lambda item: item[0])[1]
    if page_candidates:
        return page_candidates[0]
    return None


def parse_search(html: str, source_url: str, retrieved_at: str) -> list[dict[str, object]]:
    """Parse a Gazette result table without treating an unexpected blank page as success."""
    rows: list[dict[str, object]] = []
    for body in re.findall(r'<tr\b[^>]*class="[^"]*\bgroup\b[^"]*"[^>]*>(.*?)</tr>', html, flags=re.I | re.S):
        match = re.search(r'href="(/notice/id/([^"/?#]+))"[^>]*>(.*?)</a>', body, flags=re.I | re.S)
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", body, flags=re.I | re.S)
        if not match or len(cells) < 3:
            continue
        notice_id = unescape(match.group(2)).strip()
        title = _title(match.group(3))
        published_on = _date(cells[0])
        if not published_on:
            raise ValueError(f"Gazette search result {notice_id or '<unknown>'} had an unparseable publication date")
        if not notice_id or not title:
            raise ValueError("Gazette search result was missing required identifier or title")
        acts = [_text(value) for value in re.findall(r"<span\b[^>]*>(.*?)</span>", cells[3], flags=re.I | re.S)] if len(cells) > 3 else []
        rows.append(
            {
                "id": notice_id,
                "title": title,
                "published_on": published_on,
                "notice_type": _text(cells[2]),
                "acts": [act for act in acts if act],
                "source_url": urljoin(source_url, match.group(1)),
                "retrieved_at": retrieved_at,
                "legal_effect": "not determined by this connector",
            }
        )
    if not rows and not re.search(r"no (notices|results) (were )?found", html, flags=re.I):
        raise ValueError("Gazette search page contained no recognisable result records")
    return rows


def notice_type_codes(html: str) -> dict[str, str]:
    select = re.search(r'<select\b[^>]*id="Form_NoticeSearch_noticeType"[^>]*>(.*?)</select>', html, flags=re.I | re.S)
    if not select:
        raise ValueError("Gazette notice-type selector was not found")
    values: dict[str, str] = {}
    for code, label in re.findall(r'<option\b[^>]*value="([^"]*)"[^>]*>(.*?)</option>', select.group(1), flags=re.I | re.S):
        name = _text(label)
        if code and name:
            values[name.casefold()] = unescape(code)
    if not values:
        raise ValueError("Gazette notice-type selector contained no options")
    return values


def parse_notice(html: str, source_url: str, retrieved_at: str) -> dict[str, object]:
    """Parse a full public notice while preserving official text and provenance."""
    notice_html = _extract_div_inner_html(html, frozenset({"notice"}))
    title = re.search(r'<h2\b[^>]*class="[^"]*\bci-notice-title\b[^"]*"[^>]*>(.*?)</h2>', html, flags=re.I | re.S)
    ident = re.search(r"Notice Number\s*</h3>\s*</dt>\s*<dd\b[^>]*>(.*?)</dd>", html, flags=re.I | re.S)
    content_html = (
        _extract_div_inner_html(notice_html, frozenset({"content", "font-serif"}))
        if notice_html is not None
        else None
    )
    date_block = re.search(r"Publication Date\s*</dt>\s*<dd\b[^>]*>(.*?)</dd>", html, flags=re.I | re.S)
    type_match = re.search(r"Notice Type\s*</dt>\s*<dd\b[^>]*>(.*?)</dd>", html, flags=re.I | re.S)
    if notice_html is None or not title or not ident or content_html is None or not date_block:
        raise ValueError("Gazette notice page did not match the expected public notice schema")
    published_on = _date(date_block.group(1))
    if not published_on:
        raise ValueError("Gazette notice publication date did not match the expected format")
    notice_id = _text(ident.group(1))
    title_text = _text(title.group(1))
    text = _text(content_html)
    if not notice_id or not title_text or not text:
        raise ValueError("Gazette notice page was missing required notice fields")
    tags_block = re.search(r'<dd\b[^>]*class="[^"]*\btags\b[^"]*"[^>]*>(.*?)</dd>', notice_html, flags=re.I | re.S)
    tags = [_text(value) for value in re.findall(r"<a\b[^>]*>(.*?)</a>", tags_block.group(1), flags=re.I | re.S)] if tags_block else []
    pdf = re.search(r'href="([^"]*/notice/id/[^"/]+/pdf)"', html, flags=re.I)

    def meta(label: str) -> str | None:
        match = re.search(rf"{re.escape(label)}\s*</h3>\s*</dt>\s*<dd\b[^>]*>(.*?)</dd>", html, flags=re.I | re.S)
        return _text(match.group(1)) if match else None

    authority_tags = [
        tag for tag in tags
        if re.search(r"\b(?:Authority|Commission|Ministry|Department|Council|Agency|Board|Registrar|Minister|Police|Office|Service|Corporation)\b", tag, re.I)
    ]
    relationships: list[dict[str, str]] = []
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        relation = next((word for word in ("amends", "amended", "revokes", "revoked", "corrects", "corrected", "replaces", "replaced") if re.search(rf"\b{word}\b", sentence, re.I)), None)
        if not relation:
            continue
        for related_id in re.findall(r"\b[0-9]{4}-[a-z]{2,4}[0-9]+\b", sentence, re.I):
            if related_id.casefold() != notice_id.casefold():
                relationships.append({"id": related_id, "relationship_text": relation, "context": sentence[:500]})
    return {
        "id": notice_id,
        "title": title_text,
        "published_on": published_on,
        "notice_type": _text(type_match.group(1)) if type_match else None,
        "tags": tags,
        "authority_tags": authority_tags,
        "issuing_authority": authority_tags[0] if len(authority_tags) == 1 else None,
        "related_notices": relationships,
        "page_number": meta("Page Number"),
        "issue_number": meta("Issue Number"),
        "text": text,
        "pdf_url": urljoin(source_url, pdf.group(1)) if pdf else None,
        "source_url": source_url,
        "retrieved_at": retrieved_at,
        "legal_effect": "not determined by this connector",
    }
