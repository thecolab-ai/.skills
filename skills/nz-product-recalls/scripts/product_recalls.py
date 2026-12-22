"""Structured parsers for Product Safety New Zealand recall HTML."""
from __future__ import annotations

import html
from html.parser import HTMLParser
import re
from urllib.parse import urljoin

_CHROME_TAGS = frozenset({"header", "footer", "nav", "aside", "script", "style"})


class _BodyTextExtractor(HTMLParser):
    """Extract plain body text while stripping nested chrome/script/style regions."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip_stack: list[str] = []
        self._chunks: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lower = tag.lower()
        if lower in _CHROME_TAGS:
            self._skip_stack.append(lower)
        elif not self._skip_stack:
            self._chunks.append(" ")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if not self._skip_stack:
            self._chunks.append(" ")

    def handle_endtag(self, tag: str) -> None:
        lower = tag.lower()
        if lower in _CHROME_TAGS:
            for idx in range(len(self._skip_stack) - 1, -1, -1):
                if self._skip_stack[idx] == lower:
                    del self._skip_stack[idx:]
                    break
        elif not self._skip_stack:
            self._chunks.append(" ")

    def handle_data(self, data: str) -> None:
        if not self._skip_stack:
            self._chunks.append(data)

    def get_text(self) -> str:
        return " ".join("".join(self._chunks).split())


def _extract_body_text(text: str) -> str:
    parser = _BodyTextExtractor()
    parser.feed(text)
    parser.close()
    return parser.get_text()


def clean(value: str) -> str:
    stripped = re.sub(r"<(?:script|style)\b.*?</(?:script|style)>", " ", value, flags=re.S | re.I)
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", stripped)).split())


def _extract_div_by_class(text: str, class_name: str) -> str | None:
    start_m = re.search(
        rf'<div\b[^>]*class="[^"]*\b{re.escape(class_name)}\b[^"]*"[^>]*>',
        text,
        re.I,
    )
    if not start_m:
        return None
    depth = 1
    pos = start_m.end()
    for tag_m in re.finditer(r"<(/?)div\b[^>]*>", text[pos:], re.I):
        if tag_m.group(1):
            depth -= 1
            if depth == 0:
                return text[pos : pos + tag_m.start()]
        else:
            depth += 1
    return None


_RESULT_SENTENCE = re.compile(
    r'^Found ([\d,]+) results?(?: for "(?P<term>.*)")? in "(?P<category>[^"]*)"$', re.I
)


def parse_total(text: str) -> dict[str, object]:
    """Read the site's own result sentence: its total, and the filters it says it applied."""
    node = re.search(r'<p\b[^>]*class="[^"]*\brecalls__resultsentence\b[^"]*"[^>]*>(.*?)</p>', text, re.S | re.I)
    match = _RESULT_SENTENCE.match(clean(node.group(1))) if node else None
    if not match:
        raise ValueError("Product Safety listing did not state its result total")
    return {
        "total": int(match.group(1).replace(",", "")),
        "term": match.group("term"),
        "category": match.group("category"),
    }


def parse_categories(text: str) -> dict[str, str]:
    """Map the listing form's category labels to the site's category numbers."""
    found = re.findall(
        r'<input\b[^>]*\bname="category"[^>]*\bvalue="(\d+)"[^>]*>\s*<label\b[^>]*>(.*?)<span', text, re.S | re.I
    )
    categories = {clean(label): number for number, label in found}
    if not categories:
        raise ValueError("Product Safety listing did not contain its category filter")
    return categories


def site_terms(term: str) -> tuple[list[str], list[str]]:
    """Split a query into words the site can find and words it cannot.

    The site indexes text split on punctuation and omits single characters and
    tokens that mix letters with digits. It answers "Found 0 results" for
    "children's", "e-scooter" or "S2068" even when notices contain them, so
    sending those unchanged would produce a false empty result.
    """
    usable: list[str] = []
    unusable: list[str] = []
    for token in re.findall(r"[^\W_]+", re.sub(r"['\u2019]s\b", "", term)):
        mixed = any(char.isdigit() for char in token) and any(char.isalpha() for char in token)
        (unusable if mixed or len(token) < 2 else usable).append(token)
    return usable, unusable


def parse_list(text: str, base: str, retrieved_at: str) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for block in re.findall(r'<article\b[^>]*class="[^"]*\brecall\b[^"]*".*?</article>', text, re.S | re.I):
        link = re.search(r'<a\b[^>]*href="([^"]+)"[^>]*>', block, re.I)
        published = re.search(r'<time\b[^>]*datetime="([^"]+)"', block, re.I)
        title = re.search(r'<h1\b[^>]*class="[^"]*\brecall__title\b[^"]*"[^>]*>(.*?)</h1>', block, re.S | re.I)
        if not (link and published and title):
            continue
        url = urljoin(base, html.unescape(link.group(1)))
        rows.append({
            "id": url.rstrip("/").split("/")[-1], "title": clean(title.group(1)), "published": published.group(1),
            "categories": [clean(value) for value in re.findall(r'<li\b[^>]*class="[^"]*\brecall__category\b[^"]*"[^>]*>.*?<a[^>]*>(.*?)</a>', block, re.S | re.I)],
            "status": "published", "active": None, "source_url": url, "retrieved_at": retrieved_at,
        })
    if not rows and not re.search(r"no recalls", text, re.I):
        raise ValueError("Product Safety listing contained no recognisable recall articles")
    return rows


def _section(text: str, heading: str) -> str | None:
    match = re.search(
        rf'<h[2-4][^>]*>\s*{re.escape(heading)}\s*</h[2-4]>\s*(.*?)'
        r'(?=<h[2-4]\b|<div\b[^>]*class="[^"]*\brecall__info(?:--|\b)|</(?:section|article)>|$)',
        text,
        re.S | re.I,
    )
    return clean(match.group(1)) if match else None


SEARCH_CONTENT_FIELDS = (
    "id",
    "title",
    "categories",
    "product_identifiers",
    "supplier",
    "responsible_agency",
    "hazard",
    "remedy",
)


def _stringify_value(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        return " ".join(_stringify_value(item) for item in value if item is not None)
    return str(value)


def matches_filter(row: dict[str, object], command: str, term: str) -> bool:
    """Match a CLI filter only against its declared structured field."""
    needle = term.casefold().strip()
    if not needle:
        return False
    field = {"supplier": "supplier", "category": "categories", "hazard": "hazard"}.get(command)
    if field:
        value = row.get(field)
        if value is None:
            return False
        return needle in _stringify_value(value).casefold()
    haystack = " ".join(_stringify_value(row.get(key)) for key in SEARCH_CONTENT_FIELDS)
    return needle in haystack.casefold()


def parse_detail(text: str, source: str, retrieved_at: str) -> dict[str, object]:
    title = re.search(r'<h1\b[^>]*class="[^"]*\brecall__title\b[^"]*"[^>]*>(.*?)</h1>', text, re.S | re.I) or re.search(r'<h1\b[^>]*>(.*?)</h1>', text, re.S | re.I)
    if not title:
        raise ValueError("Product Safety detail missing title")
    date_match = re.search(r'<(?:time|div)\b([^>]*\bclass="[^"]*\brecall__date\b[^"]*"[^>]*)>(.*?)</(?:time|div)>', text, re.S | re.I)
    published = None
    if date_match:
        dt_attr = re.search(r'\bdatetime="([^"]+)"', date_match.group(1), re.I)
        published = dt_attr.group(1).strip() if dt_attr else clean(date_match.group(2))
    plain = _extract_body_text(text)
    if re.search(r"recall (?:is |has been )?(?:closed|ended|withdrawn|no longer active)", plain, re.I):
        status, active = "closed", False
    elif re.search(r"(?:active|current) recall\b", plain, re.I):
        status, active = "active", True
    else:
        status, active = "published", None
    hazard_html = _extract_div_by_class(text, "recall__info--hazard")
    action_html = _extract_div_by_class(text, "recall__info--whattodo")
    hazard = clean(hazard_html) if hazard_html is not None else _section(text, "Hazard")
    remedy = clean(action_html) if action_html is not None else _section(text, "What to do")
    # Every live notice sampled from 2012 to 2026 states both its hazard and what
    # to do; supplier and identifier sections are sometimes empty. A page with
    # neither is a holding, maintenance or error page served with HTTP 200.
    if not (hazard or remedy):
        raise ValueError("Product Safety page has no hazard or remedy section, so it is not a recall notice")
    return {
        "id": source.rstrip("/").split("/")[-1], "title": clean(title.group(1)),
        "published": published,
        "status": status, "active": active,
        "product_identifiers": _section(text, "Product Identifiers"),
        "supplier": _section(text, "Supplier Contact"), "responsible_agency": _section(text, "Responsible Agency"),
        "hazard": hazard,
        "remedy": remedy,
        "source_url": source, "retrieved_at": retrieved_at,
    }
