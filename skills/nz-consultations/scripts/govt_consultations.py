"""Parse the official New Zealand Government consultation listing."""

from __future__ import annotations

from datetime import date
from html.parser import HTMLParser
import re
from urllib.parse import urljoin, urlparse

VOID_ELEMENTS = frozenset(
    {
        "area",
        "base",
        "br",
        "col",
        "embed",
        "hr",
        "img",
        "input",
        "link",
        "meta",
        "param",
        "source",
        "track",
        "wbr",
    }
)

_MONTHS = {
    "jan": 1,
    "january": 1,
    "feb": 2,
    "february": 2,
    "mar": 3,
    "march": 3,
    "apr": 4,
    "april": 4,
    "may": 5,
    "jun": 6,
    "june": 6,
    "jul": 7,
    "july": 7,
    "aug": 8,
    "august": 8,
    "sep": 9,
    "sept": 9,
    "september": 9,
    "oct": 10,
    "october": 10,
    "nov": 11,
    "november": 11,
    "dec": 12,
    "december": 12,
}
_FULL_DATE_RE = re.compile(r"^(\d{1,2})\s+([A-Za-z]+\.?)\s+(\d{4})$")
_DAY_MONTH_RE = re.compile(r"^(\d{1,2})\s+([A-Za-z]+\.?)$")
_DAY_ONLY_RE = re.compile(r"^(\d{1,2})$")
_RANGE_SPLIT_RE = re.compile(r"\s+to\s+|\s*[–—-]\s*", re.IGNORECASE)
_SINGLE_PREFIX_RE = re.compile(r"^(opens|opening|closes|closing)(?:\s+on)?\s+", re.IGNORECASE)


def _classes(attributes: list[tuple[str, str | None]]) -> set[str]:
    value = dict(attributes).get("class") or ""
    return set(value.split())


class _ConsultationParser(HTMLParser):
    def __init__(self, base_url: str, retrieved_at: str) -> None:
        super().__init__(convert_charrefs=True)
        self.base_url = base_url
        self.retrieved_at = retrieved_at
        self.depth = 0
        self.item_depth: int | None = None
        self.item: dict[str, object] | None = None
        self.field_stack: list[tuple[int, str]] = []
        self.rows: list[dict[str, object]] = []
        self.anchor_depth: int | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() in VOID_ELEMENTS:
            return
        self.depth += 1
        classes = _classes(attrs)
        if tag == "div" and "cl-item" in classes and self.item is None:
            self.item_depth = self.depth
            self.item = {"retrieved_at": self.retrieved_at}
        if self.item is None:
            return
        field = next(
            (
                name
                for css, name in (
                    ("cli-title", "title"),
                    ("cli-agencies", "agency"),
                    ("cli-date", "date_text"),
                    ("cli-status", "status"),
                    ("cli-description", "summary"),
                    ("cli-link", "link"),
                )
                if css in classes
            ),
            None,
        )
        if field:
            self.field_stack.append((self.depth, field))
            self.item.setdefault(field, "")
        if tag == "a" and self.item is not None:
            href = dict(attrs).get("href")
            if href:
                self.item.setdefault("_links", [])
                self.item["_links"].append({"url": urljoin(self.base_url, href), "text": ""})
                self.anchor_depth = self.depth

    def handle_data(self, data: str) -> None:
        if self.item is not None and self.anchor_depth is not None and self.item.get("_links"):
            self.item["_links"][-1]["text"] += " " + data
        if self.item is None or not self.field_stack:
            return
        field = self.field_stack[-1][1]
        self.item[field] = str(self.item.get(field, "")) + " " + data

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in VOID_ELEMENTS:
            return
        if self.item is not None:
            if tag == "a" and self.anchor_depth == self.depth:
                self.anchor_depth = None
            while self.field_stack and self.field_stack[-1][0] == self.depth:
                self.field_stack.pop()
            if tag == "div" and self.item_depth == self.depth:
                self._finish_item()
        self.depth = max(0, self.depth - 1)

    def _finish_item(self) -> None:
        assert self.item is not None
        for field in ("title", "agency", "date_text", "status", "summary"):
            self.item[field] = " ".join(str(self.item.get(field, "")).split())
        links = self.item.pop("_links", [])
        for link in links:
            link["text"] = " ".join(str(link.get("text", "")).split())
        submission = next(
            (link["url"] for link in links if any(token in f"{link['text']} {link['url']}".casefold() for token in ("submit", "submission", "have your say", "survey"))),
            None,
        )
        detail = next((link["url"] for link in links if link["url"] != submission), None) or submission
        source_url = str(detail or "")
        if self.item["title"] and source_url:
            slug = urlparse(source_url).path.rstrip("/").split("/")[-1]
            self.item["id"] = slug or source_url
            self.item["status"] = str(self.item["status"]).lower()
            self.item.update(parse_date_range(str(self.item["date_text"])))
            self.item["closing_time_precision"] = "date_only"
            self.item["closing_timezone"] = None
            self.item["detail_url"] = detail
            self.item["submission_url"] = submission
            self.item["source_url"] = source_url
            self.item.pop("link", None)
            self.rows.append(self.item)
        self.item = None
        self.item_depth = None
        self.anchor_depth = None
        self.field_stack.clear()


def _parse_month(token: str) -> int | None:
    return _MONTHS.get(token.rstrip(".").lower())


def _parse_full_date(text: str) -> date | None:
    match = _FULL_DATE_RE.match(text)
    if not match:
        return None
    day_str, month_str, year_str = match.groups()
    month = _parse_month(month_str)
    if month is None:
        return None
    return date(int(year_str), month, int(day_str))


def parse_date_range(value: str) -> dict[str, str | None]:
    """Parse listing date ranges such as ``15 Jun to 28 Jul 2026`` or ``15 Dec 2025 to 31 Jan 2026``."""
    if not isinstance(value, str):
        return {"opens_on": None, "closes_on": None}
    normalized = " ".join(value.split())
    if not normalized:
        return {"opens_on": None, "closes_on": None}
    try:
        parts = _RANGE_SPLIT_RE.split(normalized, maxsplit=1)
        if len(parts) == 2:
            start_text, end_text = parts[0].strip(), parts[1].strip()
            end = _parse_full_date(end_text)
            if end is None:
                return {"opens_on": None, "closes_on": None}
            start = _parse_full_date(start_text)
            if start is not None:
                if start > end:
                    return {"opens_on": None, "closes_on": None}
                return {"opens_on": start.isoformat(), "closes_on": end.isoformat()}
            day_month = _DAY_MONTH_RE.match(start_text)
            if day_month:
                start_day = int(day_month.group(1))
                start_month = _parse_month(day_month.group(2))
                if start_month is None:
                    return {"opens_on": None, "closes_on": None}
                start_year = end.year - 1 if (start_month, start_day) > (end.month, end.day) else end.year
                start = date(start_year, start_month, start_day)
                return {"opens_on": start.isoformat(), "closes_on": end.isoformat()}
            day_only = _DAY_ONLY_RE.match(start_text)
            if day_only:
                start = date(end.year, end.month, int(day_only.group(1)))
                if start > end:
                    return {"opens_on": None, "closes_on": None}
                return {"opens_on": start.isoformat(), "closes_on": end.isoformat()}
            return {"opens_on": None, "closes_on": None}

        prefix_match = _SINGLE_PREFIX_RE.match(normalized)
        if prefix_match:
            prefix = prefix_match.group(1).lower()
            single = _parse_full_date(normalized[prefix_match.end() :].strip())
            if single is None:
                return {"opens_on": None, "closes_on": None}
            if prefix in {"opens", "opening"}:
                return {"opens_on": single.isoformat(), "closes_on": None}
            return {"opens_on": None, "closes_on": single.isoformat()}

        single = _parse_full_date(normalized)
        if single is not None:
            return {"opens_on": None, "closes_on": single.isoformat()}
        return {"opens_on": None, "closes_on": None}
    except (TypeError, ValueError):
        return {"opens_on": None, "closes_on": None}


def parse_consultations(html: str, source_url: str, retrieved_at: str) -> list[dict[str, object]]:
    parser = _ConsultationParser(source_url, retrieved_at)
    parser.feed(html)
    if not parser.rows:
        raise ValueError("Government consultation listing contained no consultation records")
    return parser.rows
