#!/usr/bin/env python3
from __future__ import annotations

import argparse
import html
import json
import math
import pathlib
import posixpath
import re
import sys
import urllib.parse
import zipfile
from datetime import datetime, timedelta
from html.parser import HTMLParser
from io import BytesIO
from typing import Any
from xml.etree import ElementTree as ET

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from result_contract import (  # noqa: E402
    EXIT_BLOCKED,
    EXIT_INVALID_INPUT,
    EXIT_SCHEMA_FAILURE,
    EXIT_UNSAFE_OPERATION,
    EXIT_UPSTREAM_UNAVAILABLE,
)


GETS_BASE = "https://www.gets.govt.nz"
GETS_RSS_URL = f"{GETS_BASE}/ExternalRSSFeed.htm"
GETS_STATUS_PATHS = {
    "open": "ExternalIndex.htm",
    "late": "ExternalLateTenderList.htm",
    "closed": "ExternalClosedTenderList.htm",
    "completed": "ExternalAwardedTenderList.htm",
    "awarded": "ExternalAwardedTenderList.htm",
}
GETS_SEARCH_PATH = "ExternalTenderSearching.htm"
GETS_DETAIL_URL = f"{GETS_BASE}/ExternalTenderDetails.htm"
CKAN_PACKAGE_URL = (
    "https://catalogue.data.govt.nz/api/3/action/package_show?"
    "id=new-zealand-government-procurement-award-notices"
)
MBIE_OPEN_DATA_PAGE = (
    "https://www.mbie.govt.nz/cross-government-functions/"
    "new-zealand-government-procurement-and-property/open-data"
)
SSC_PAGE = (
    "https://www.procurement.govt.nz/data-and-reporting/reporting/"
    "significant-service-contracts-framework/"
)
SSC_DASHBOARD_URL = (
    "https://www.procurement.govt.nz/assets/procurement-property/documents/"
    "significant-services-contract-dashboard.xlsx?m=ca63730c2622cedad7f919fed42e140be24ba4db"
)

GETS_ALLOWED_HOSTS = frozenset({"www.gets.govt.nz"})
CKAN_ALLOWED_HOSTS = frozenset({"catalogue.data.govt.nz"})
SSC_ALLOWED_HOSTS = frozenset({"www.procurement.govt.nz"})
ALLOWED_HOSTS = frozenset(
    {
        "catalogue.data.govt.nz",
        "www.gets.govt.nz",
        "www.mbie.govt.nz",
        "www.procurement.govt.nz",
    }
)
REDSHIELD_MARKERS = (
    "invalid request: support id",
    "red-shield.net",
    "your request has been blocked for security purposes",
)


class SkillError(Exception):
    def __init__(self, message: str, *, code: int = EXIT_UPSTREAM_UNAVAILABLE) -> None:
        super().__init__(message)
        self.code = code


def die(message: str, code: int = EXIT_UPSTREAM_UNAVAILABLE) -> None:
    print(f"gets-procurement-nz: {message}", file=sys.stderr)
    raise SystemExit(code)


def is_redshield_block(content: str | bytes) -> bool:
    if isinstance(content, bytes):
        text = content[:8192].decode("utf-8", "replace")
    else:
        text = content[:8192]
    lower = text.lower()
    return any(marker in lower for marker in REDSHIELD_MARKERS)


def validate_allowed_url(url: str, allowed_hosts: frozenset[str] = ALLOWED_HOSTS) -> str:
    try:
        parsed = urllib.parse.urlparse(url)
        port = parsed.port
    except ValueError as exc:
        raise SkillError(f"unsafe URL rejected: {url!r}", code=EXIT_UNSAFE_OPERATION) from exc
    hostname = (parsed.hostname or "").lower().rstrip(".")
    if (
        parsed.scheme.lower() != "https"
        or not hostname
        or hostname not in allowed_hosts
        or parsed.username is not None
        or parsed.password is not None
        or port not in {None, 443}
    ):
        raise SkillError(
            f"unsafe URL rejected (allowed hosts: {', '.join(sorted(allowed_hosts))}): {url}",
            code=EXIT_UNSAFE_OPERATION,
        )
    return url


def _classify_fetch_error(url: str, exc: nzfetch.FetchError) -> SkillError:
    if isinstance(exc, nzfetch.RateLimited):
        return SkillError(
            f"blocked: rate_limited calling {url} (retry_after={exc.retry_after}): {exc}",
            code=EXIT_BLOCKED,
        )
    if isinstance(exc, nzfetch.Blocked):
        return SkillError(f"blocked: network error calling {url}: {exc}", code=EXIT_BLOCKED)
    message = str(exc)
    lower = message.lower()
    if any(
        marker in lower
        for marker in (
            "not in the declared allowlist",
            "https redirect downgrade",
            "cross-origin redirect",
        )
    ):
        return SkillError(f"unsafe redirect or URL calling {url}: {message}", code=EXIT_UNSAFE_OPERATION)
    if "invalid json" in lower:
        return SkillError(f"parser failure calling {url}: {message}", code=EXIT_SCHEMA_FAILURE)
    return SkillError(f"network error calling {url}: {message}", code=EXIT_UPSTREAM_UNAVAILABLE)


def fetch_bytes(
    url: str,
    timeout: int = 10,
    accept: str = "*/*",
    *,
    allowed_hosts: frozenset[str] = ALLOWED_HOSTS,
) -> bytes:
    validate_allowed_url(url, allowed_hosts)
    try:
        body, _ct, _final = nzfetch.fetch_bytes(
            url,
            timeout=timeout,
            accept=accept,
            expect_json=False,
            allowed_hosts=allowed_hosts,
        )
    except nzfetch.FetchError as exc:
        raise _classify_fetch_error(url, exc) from exc
    if is_redshield_block(body):
        raise SkillError(f"blocked: RedShield WAF blocked {url}", code=EXIT_BLOCKED)
    return body


def fetch_text(
    url: str,
    timeout: int = 10,
    accept: str = "text/html,*/*",
    *,
    allowed_hosts: frozenset[str] = ALLOWED_HOSTS,
) -> str:
    validate_allowed_url(url, allowed_hosts)
    try:
        text = nzfetch.fetch_text(
            url,
            timeout=timeout,
            accept=accept,
            allowed_hosts=allowed_hosts,
        )
    except nzfetch.FetchError as exc:
        raise _classify_fetch_error(url, exc) from exc
    if is_redshield_block(text):
        raise SkillError(f"blocked: RedShield WAF blocked {url}", code=EXIT_BLOCKED)
    return text


def clean_text(value: str) -> str:
    value = html.unescape(value or "")
    value = re.sub(r"\s+", " ", value)
    return value.strip()


def normalise_label(value: str) -> str:
    value = clean_text(value).lower()
    value = value.replace("#", "number")
    value = re.sub(r"[^a-z0-9]+", "_", value)
    return value.strip("_")


def absolute_url(url: str) -> str:
    url = urllib.parse.urljoin(GETS_BASE + "/", url)
    return url.replace("https://www.gets.govt.nz//", "https://www.gets.govt.nz/")


def maybe_none(value: str) -> str | None:
    value = clean_text(value)
    if not value or value == "[None]" or value.lower() == "none":
        return None
    return value


def parse_finite_float(raw: str, label: str) -> float:
    try:
        value = float(raw)
    except (TypeError, ValueError) as exc:
        raise SkillError(f"source schema error: invalid {label}: {raw!r}", code=EXIT_SCHEMA_FAILURE) from exc
    if not math.isfinite(value):
        raise SkillError(f"source schema error: non-finite {label}: {raw!r}", code=EXIT_SCHEMA_FAILURE)
    return value


def excel_date(value: str) -> str | None:
    try:
        serial = float(value)
    except (TypeError, ValueError):
        return maybe_none(value)
    if not math.isfinite(serial):
        raise SkillError(f"source schema error: non-finite Excel date serial: {value!r}", code=EXIT_SCHEMA_FAILURE)
    # Excel's Windows epoch includes the 1900 leap-year bug.
    try:
        date = datetime(1899, 12, 30) + timedelta(days=serial)
    except OverflowError as exc:
        raise SkillError(
            f"source schema error: out-of-range Excel date serial: {value!r}",
            code=EXIT_SCHEMA_FAILURE,
        ) from exc
    return date.date().isoformat()


class TableHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.rows: list[list[dict[str, Any]]] = []
        self._stack: list[dict[str, Any]] = []

    def _ensure_frame(self) -> dict[str, Any]:
        if not self._stack:
            self._stack.append({"row": None, "cell": None, "li_text": None})
        return self._stack[-1]

    def _close_li(self, frame: dict[str, Any]) -> None:
        if frame["cell"] is not None and frame["li_text"] is not None:
            item = clean_text("".join(frame["li_text"]))
            if item:
                frame["cell"]["items"].append(item)
            frame["cell"]["text"].append("\n")
            frame["li_text"] = None

    def _close_cell(self, frame: dict[str, Any]) -> None:
        if frame["row"] is not None and frame["cell"] is not None:
            self._close_li(frame)
            text = clean_text("".join(frame["cell"]["text"]))
            frame["row"].append(
                {
                    "text": text,
                    "hrefs": list(frame["cell"]["hrefs"]),
                    "items": list(frame["cell"]["items"]),
                    "tag": frame["cell"]["tag"],
                }
            )
            frame["cell"] = None

    def _close_row(self, frame: dict[str, Any]) -> None:
        if frame["row"] is not None:
            self._close_cell(frame)
            if any(cell["text"] or cell["hrefs"] for cell in frame["row"]):
                self.rows.append(frame["row"])
            frame["row"] = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr = {k: v or "" for k, v in attrs}
        if tag == "table":
            self._stack.append({"row": None, "cell": None, "li_text": None})
        elif tag == "tr":
            frame = self._ensure_frame()
            self._close_row(frame)
            frame["row"] = []
        elif tag in {"td", "th"}:
            frame = self._ensure_frame()
            if frame["row"] is not None:
                self._close_cell(frame)
                frame["cell"] = {"text": [], "hrefs": [], "items": [], "tag": tag}
        elif tag == "a" and self._stack and self._stack[-1]["cell"] is not None:
            href = attr.get("href")
            if href:
                self._stack[-1]["cell"]["hrefs"].append(href)
        elif tag == "li" and self._stack and self._stack[-1]["cell"] is not None:
            self._close_li(self._stack[-1])
            self._stack[-1]["li_text"] = []
        elif tag == "br" and self._stack and self._stack[-1]["cell"] is not None:
            self._stack[-1]["cell"]["text"].append("\n")

    def handle_endtag(self, tag: str) -> None:
        if not self._stack:
            return
        frame = self._stack[-1]
        if tag == "li":
            self._close_li(frame)
        elif tag in {"td", "th"}:
            self._close_cell(frame)
        elif tag == "tr":
            self._close_row(frame)
        elif tag == "table":
            self._close_row(frame)
            self._stack.pop()

    def handle_data(self, data: str) -> None:
        if self._stack and self._stack[-1]["cell"] is not None:
            frame = self._stack[-1]
            frame["cell"]["text"].append(data)
            if frame["li_text"] is not None:
                frame["li_text"].append(data)

    def close(self) -> None:
        super().close()
        while self._stack:
            frame = self._stack.pop()
            self._close_row(frame)


class SectionTextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.in_overview = False
        self._after_overview = False
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr = {k: v or "" for k, v in attrs}
        if tag == "span" and attr.get("class") == "legend":
            self.in_overview = False
            self._after_overview = True
        elif tag in {"p", "br"} and self.in_overview:
            self.parts.append("\n")
        elif tag in {"form", "script"} and self.in_overview:
            self.in_overview = False

    def handle_endtag(self, tag: str) -> None:
        if tag == "span":
            self._after_overview = False
        elif tag == "p" and self.in_overview:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        text = clean_text(data)
        if not text:
            return
        if self._after_overview and text == "Overview":
            self.in_overview = True
            self._after_overview = False
            return
        if self.in_overview:
            self.parts.append(data)

    def overview(self) -> str | None:
        text = clean_text(" ".join(self.parts))
        return text or None


def parse_table_rows(document: str) -> list[list[dict[str, Any]]]:
    parser = TableHTMLParser()
    parser.feed(document)
    parser.close()
    return parser.rows


def row_to_cells(row: list[dict[str, Any]]) -> list[str]:
    return [clean_text(cell["text"]) for cell in row]


# ExternalIndex.htm (open tenders) column headers, keyed by normalise_label()
# output. Columns are mapped by header label, never by position, so a reordered
# table still parses correctly; an unknown, missing, or duplicated header is a
# schema change and fails closed with exit 6 rather than guessing.
OPEN_LIST_HEADERS: dict[str, str] = {
    "rfx_id": "rfx_id",
    "reference_number": "reference",
    "reference": "reference",
    "title": "title",
    "tender_type": "tender_type",
    "close_date": "date",
    "organisation": "organisation",
}
OPEN_LIST_REQUIRED_FIELDS = ("rfx_id", "reference", "title", "tender_type", "date", "organisation")
RFX_ID_PATTERN = re.compile(r"\d{5,}")


def _is_header_row(row: list[dict[str, Any]]) -> bool:
    return any(normalise_label(cell["text"]) == "rfx_id" for cell in row)


def map_list_header(labels: list[str], source_url: str) -> dict[str, int]:
    """Map record fields to column indexes from a list-table header row."""
    mapping: dict[str, int] = {}
    unknown: list[str] = []
    for index, label in enumerate(labels):
        field = OPEN_LIST_HEADERS.get(normalise_label(label))
        if field is None:
            unknown.append(label or "<blank>")
            continue
        if field in mapping:
            raise SkillError(
                f"source schema error: duplicate tender table column {label!r} in {source_url}",
                code=EXIT_SCHEMA_FAILURE,
            )
        mapping[field] = index
    if unknown:
        raise SkillError(
            f"source schema error: unexpected tender table column(s) {unknown!r} in {source_url}",
            code=EXIT_SCHEMA_FAILURE,
        )
    missing = [field for field in OPEN_LIST_REQUIRED_FIELDS if field not in mapping]
    if missing:
        raise SkillError(
            f"source schema error: tender table in {source_url} is missing column(s) {missing!r}",
            code=EXIT_SCHEMA_FAILURE,
        )
    return mapping


def _row_link(row: list[dict[str, Any]]) -> str | None:
    for cell in row:
        for href in cell["hrefs"]:
            if "ExternalTenderDetails.htm" in href:
                return absolute_url(href)
    return None


def _build_list_record(
    values: dict[str, str], link: str | None, source_url: str, status: str
) -> dict[str, Any]:
    record = {
        "rfx_id": values["rfx_id"],
        "reference": maybe_none(values["reference"]),
        "title": maybe_none(values["title"]),
        "tender_type": maybe_none(values["tender_type"]),
        "date": maybe_none(values["date"]),
        "organisation": maybe_none(values["organisation"]),
        "url": link,
        "status": "completed" if status == "awarded" else status,
        "source_url": source_url,
    }
    if status in {"completed", "awarded"}:
        record["award_date"] = record.pop("date")
    elif status == "closed":
        record["closed_date"] = record.pop("date")
    else:
        record["close_date"] = record.pop("date")
    return record


def _parse_open_list(document: str, source_url: str, limit: int | None) -> list[dict[str, Any]]:
    """Parse ExternalIndex.htm strictly by header label."""
    records: list[dict[str, Any]] = []
    mapping: dict[str, int] | None = None
    width = 0
    for row in parse_table_rows(document):
        cells = row_to_cells(row)
        if _is_header_row(row):
            mapping = map_list_header(cells, source_url)
            width = len(cells)
            continue
        if not any(RFX_ID_PATTERN.fullmatch(cell or "") for cell in cells):
            continue  # layout or badge rows inside the table carry no tender
        if mapping is None:
            raise SkillError(
                f"source schema error: tender rows without a recognised header row in {source_url}",
                code=EXIT_SCHEMA_FAILURE,
            )
        if len(cells) != width:
            raise SkillError(
                f"source schema error: tender row has {len(cells)} cells but the header has {width} in {source_url}",
                code=EXIT_SCHEMA_FAILURE,
            )
        values = {field: cells[index] for field, index in mapping.items()}
        if not RFX_ID_PATTERN.fullmatch(values["rfx_id"]):
            raise SkillError(
                f"source schema error: invalid RFx ID {values['rfx_id']!r} in {source_url}",
                code=EXIT_SCHEMA_FAILURE,
            )
        records.append(_build_list_record(values, _row_link(row), source_url, "open"))
        if limit is not None and len(records) >= limit:
            break
    return records


def parse_gets_list(document: str, source_url: str, status: str, limit: int | None = None) -> list[dict[str, Any]]:
    if is_redshield_block(document):
        raise SkillError(f"blocked: RedShield WAF blocked {source_url}", code=EXIT_BLOCKED)
    if status == "open":
        return _parse_open_list(document, source_url, limit)
    # Other GETS list pages keep the legacy positional layout until their live
    # headers are verified; see references/api-notes.md.
    records: list[dict[str, Any]] = []
    for row in parse_table_rows(document):
        cells = row_to_cells(row)
        if len(cells) < 6 or not RFX_ID_PATTERN.fullmatch(cells[0] or ""):
            continue
        values = dict(zip(OPEN_LIST_REQUIRED_FIELDS, cells[:6]))
        records.append(_build_list_record(values, _row_link(row), source_url, status))
        if limit is not None and len(records) >= limit:
            break
    return records


def parse_description_table(description: str) -> dict[str, str]:
    fields: dict[str, str] = {}
    for row in parse_table_rows(description):
        cells = row_to_cells(row)
        if len(cells) >= 2:
            fields[normalise_label(cells[0])] = clean_text(cells[1])
    return fields


def parse_rss_items(document: bytes, limit: int | None = None) -> list[dict[str, Any]]:
    if is_redshield_block(document):
        raise SkillError("blocked: RedShield WAF blocked GETS RSS feed", code=EXIT_BLOCKED)
    payload = document.lstrip(b"\xef\xbb\xbf").lstrip()
    if not payload:
        raise SkillError("source schema error: empty GETS RSS feed", code=EXIT_SCHEMA_FAILURE)
    try:
        root = ET.fromstring(payload)
    except ET.ParseError as exc:
        raise SkillError(f"parser failure: could not parse GETS RSS XML: {exc}", code=EXIT_SCHEMA_FAILURE) from exc
    channel = root.find("channel")
    if channel is None:
        raise SkillError("source schema error: GETS RSS feed did not contain a channel", code=EXIT_SCHEMA_FAILURE)
    dc = {"dc": "http://purl.org/dc/elements/1.1/"}
    records: list[dict[str, Any]] = []
    for item in channel.findall("item"):
        description = item.findtext("description") or ""
        fields = parse_description_table(description)
        categories = [clean_text(c.text or "") for c in item.findall("category") if clean_text(c.text or "")]
        link = absolute_url(item.findtext("link") or "")
        record = {
            "rfx_id": maybe_none(fields.get("rfx_id", "")),
            "reference": maybe_none(fields.get("reference_number", "") or fields.get("reference", "")),
            "title": maybe_none(item.findtext("title") or ""),
            "tender_type": maybe_none(fields.get("tender_type", "")),
            "organisation": maybe_none(fields.get("organisation", "") or item.findtext("dc:creator", namespaces=dc) or ""),
            "open_date": maybe_none(fields.get("open_date", "")),
            "close_date": maybe_none(fields.get("close_date", "")),
            "categories": categories,
            "published": maybe_none(item.findtext("pubDate") or ""),
            "url": link or None,
            "status": "open",
            "source_url": GETS_RSS_URL,
        }
        if not record["rfx_id"]:
            match = re.search(r"[?&]id=(\d+)", link)
            if match:
                record["rfx_id"] = match.group(1)
        records.append(record)
        if limit is not None and len(records) >= limit:
            break
    return records


def parse_detail(document: str, source_url: str) -> dict[str, Any]:
    if is_redshield_block(document):
        raise SkillError(f"blocked: RedShield WAF blocked {source_url}", code=EXIT_BLOCKED)
    rows = parse_table_rows(document)
    fields: dict[str, Any] = {}
    for row in rows:
        cells = row_to_cells(row)
        if len(cells) != 2:
            continue
        key = normalise_label(cells[0])
        if not key:
            continue
        value = maybe_none(cells[1])
        if key in {"categories", "regions"} and value:
            fields[key] = row[1].get("items") or [value]
        else:
            fields[key] = value

    overview_parser = SectionTextParser()
    overview_parser.feed(document)
    overview = overview_parser.overview()
    title_match = re.search(r"<title>(.*?)</title>", document, re.S | re.I)
    page_title = clean_text(title_match.group(1)) if title_match else None
    rfx_id = fields.get("rfx_id")
    if not rfx_id:
        match = re.search(r"[?&]id=(\d+)", source_url)
        if match:
            rfx_id = match.group(1)

    detail_signals = (
        fields.get("rfx_id"),
        fields.get("tender_name"),
        fields.get("reference_number"),
        fields.get("open_date"),
        fields.get("close_date"),
        fields.get("tender_type"),
        fields.get("department_business_unit"),
        fields.get("contact"),
        overview,
    )
    if not any(detail_signals):
        raise SkillError(
            f"source schema error: no tender detail fields found in {source_url}",
            code=EXIT_SCHEMA_FAILURE,
        )

    return {
        "kind": "tender",
        "source": "GETS",
        "source_url": source_url,
        "rfx_id": rfx_id,
        "reference": fields.get("reference_number"),
        "title": fields.get("tender_name") or page_title,
        "open_date": fields.get("open_date"),
        "close_date": fields.get("close_date"),
        "tender_type": fields.get("tender_type"),
        "tender_coverage": fields.get("tender_coverage"),
        "organisation": organisation_from_title(page_title),
        "department_business_unit": fields.get("department_business_unit"),
        "categories": fields.get("categories") or [],
        "regions": fields.get("regions") or [],
        "exemption_reason": fields.get("exemption_reason"),
        "required_pre_qualifications": fields.get("required_pre_qualifications"),
        "contact": fields.get("contact"),
        "overview": overview,
        "raw_fields": fields,
    }


def organisation_from_title(page_title: str | None) -> str | None:
    if not page_title or " | " not in page_title:
        return None
    after_bar = page_title.split("|", 1)[1].strip()
    if " - " not in after_bar:
        return None
    return after_bar.split(" - ", 1)[0].strip() or None


def build_url(path: str, params: dict[str, Any] | None = None) -> str:
    url = urllib.parse.urljoin(GETS_BASE + "/", path)
    if params:
        query = urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
        if query:
            url = f"{url}?{query}"
    return url


def filter_records(records: list[dict[str, Any]], keyword: str | None = None, agency: str | None = None) -> list[dict[str, Any]]:
    keyword_l = keyword.lower() if keyword else None
    agency_l = agency.lower() if agency else None
    results = []
    for record in records:
        haystack = " ".join(str(record.get(k) or "") for k in ["title", "organisation", "reference", "rfx_id"]).lower()
        if keyword_l and keyword_l not in haystack:
            continue
        if agency_l and agency_l not in str(record.get("organisation") or "").lower():
            continue
        results.append(record)
    return results


def get_open_tenders(limit: int | None, timeout: int) -> list[dict[str, Any]]:
    data = fetch_bytes(
        GETS_RSS_URL,
        timeout=timeout,
        accept="application/rss+xml,application/xml,*/*",
        allowed_hosts=GETS_ALLOWED_HOSTS,
    )
    return parse_rss_items(data, limit=limit)


def get_status_tenders(status: str, page: int, limit: int | None, timeout: int) -> tuple[list[dict[str, Any]], str]:
    path = GETS_STATUS_PATHS[status]
    url = build_url(path, {"page": page if page != 1 else None})
    document = fetch_text(url, timeout=timeout, allowed_hosts=GETS_ALLOWED_HOSTS)
    records = parse_gets_list(document, url, status=status, limit=limit)
    if not records and (page == 1 or "treetbl" not in document.lower()):
        raise SkillError(
            f"source schema error: no tender rows found in {url}",
            code=EXIT_SCHEMA_FAILURE,
        )
    return records, url


def get_search_tenders(query: str, page: int, limit: int | None, timeout: int) -> tuple[list[dict[str, Any]], str]:
    url = build_url(GETS_SEARCH_PATH, {"SearchingText": query, "page": page if page != 1 else None})
    document = fetch_text(url, timeout=timeout, allowed_hosts=GETS_ALLOWED_HOSTS)
    records = parse_gets_list(document, url, status="search", limit=limit)
    if not records and "treetbl" not in document.lower():
        raise SkillError(
            f"source schema error: unexpected GETS search HTML from {url}",
            code=EXIT_SCHEMA_FAILURE,
        )
    return records, url


def collect_awards(agency: str | None, pages: int, limit: int, timeout: int) -> tuple[list[dict[str, Any]], list[str]]:
    records: list[dict[str, Any]] = []
    urls: list[str] = []
    for page in range(1, pages + 1):
        page_records, url = get_status_tenders("completed", page, None, timeout)
        urls.append(url)
        records.extend(filter_records(page_records, agency=agency))
        if len(records) >= limit:
            break
    return records[:limit], urls


def ckan_award_sources(timeout: int) -> tuple[list[dict[str, Any]], str | None]:
    validate_allowed_url(CKAN_PACKAGE_URL, CKAN_ALLOWED_HOSTS)
    try:
        data = nzfetch.fetch_json(
            CKAN_PACKAGE_URL,
            timeout=timeout,
            allowed_hosts=CKAN_ALLOWED_HOSTS,
        )
    except nzfetch.FetchError as exc:
        raise _classify_fetch_error(CKAN_PACKAGE_URL, exc) from exc
    if not isinstance(data, dict):
        raise SkillError(
            "source schema error: data.govt.nz response is not a JSON object",
            code=EXIT_SCHEMA_FAILURE,
        )
    if not data.get("success"):
        raise SkillError(
            f"source schema error: data.govt.nz success=false: {data.get('error')}",
            code=EXIT_SCHEMA_FAILURE,
        )
    result = data.get("result")
    if not isinstance(result, dict):
        raise SkillError(
            "source schema error: data.govt.nz result field is missing or invalid",
            code=EXIT_SCHEMA_FAILURE,
        )
    raw_resources = result.get("resources")
    if not isinstance(raw_resources, list):
        raise SkillError(
            "source schema error: data.govt.nz resources field is missing or invalid",
            code=EXIT_SCHEMA_FAILURE,
        )
    resources = []
    for item in raw_resources:
        if not isinstance(item, dict):
            raise SkillError(
                "source schema error: data.govt.nz resource entry is not an object",
                code=EXIT_SCHEMA_FAILURE,
            )
        resources.append(
            {
                "name": item.get("name"),
                "format": item.get("format"),
                "url": item.get("url"),
                "resource_id": item.get("id"),
                "mimetype": item.get("mimetype"),
            }
        )
    return resources, None


def normalise_xlsx_target(target: str) -> str:
    cleaned = target.strip().replace("\\", "/")
    if not cleaned:
        raise SkillError("source schema error: empty worksheet target in XLSX workbook", code=EXIT_SCHEMA_FAILURE)
    if cleaned.startswith("/"):
        joined = cleaned.lstrip("/")
    elif cleaned.startswith("xl/"):
        joined = cleaned
    else:
        joined = "xl/" + cleaned
    normalised = posixpath.normpath(joined).lstrip("/")
    if normalised.startswith("../") or normalised == "..":
        raise SkillError(
            f"source schema error: invalid worksheet target in XLSX workbook: {target!r}",
            code=EXIT_SCHEMA_FAILURE,
        )
    return normalised


def read_xlsx_rows(data: bytes, sheet_name: str) -> list[dict[str, str]]:
    if is_redshield_block(data):
        raise SkillError("blocked: RedShield WAF blocked XLSX workbook", code=EXIT_BLOCKED)
    ns = {
        "main": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
        "rel": "http://schemas.openxmlformats.org/package/2006/relationships",
    }
    try:
        with zipfile.ZipFile(BytesIO(data)) as archive:
            workbook = ET.fromstring(archive.read("xl/workbook.xml"))
            rels = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
            relationship_targets = {
                rel.attrib["Id"]: rel.attrib["Target"]
                for rel in rels.findall("rel:Relationship", ns)
                if "Id" in rel.attrib and "Target" in rel.attrib
            }
            sheet_path = None
            for sheet in workbook.findall("main:sheets/main:sheet", ns):
                if sheet.attrib.get("name") == sheet_name:
                    rid = sheet.attrib.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")
                    target = relationship_targets.get(rid or "")
                    if target:
                        sheet_path = normalise_xlsx_target(target)
                    break
            if not sheet_path:
                raise SkillError(
                    f"source schema error: sheet not found in significant services workbook: {sheet_name}",
                    code=EXIT_SCHEMA_FAILURE,
                )

            shared: list[str] = []
            if "xl/sharedStrings.xml" in archive.namelist():
                strings = ET.fromstring(archive.read("xl/sharedStrings.xml"))
                for si in strings.findall("main:si", ns):
                    shared.append(
                        "".join(
                            t.text or ""
                            for t in si.iter("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t")
                        )
                    )

            def cell_value(cell: ET.Element) -> str:
                value_node = cell.find("main:v", ns)
                if value_node is None:
                    return ""
                value = value_node.text or ""
                if cell.attrib.get("t") == "s" and value:
                    return shared[int(value)]
                return value

            rows: list[dict[str, str]] = []
            sheet = ET.fromstring(archive.read(sheet_path))
            for row in sheet.findall(".//main:row", ns):
                values: dict[str, str] = {}
                for cell in row.findall("main:c", ns):
                    ref = cell.attrib.get("r", "")
                    column = re.sub(r"\d+", "", ref)
                    values[column] = cell_value(cell)
                rows.append(values)
            return rows
    except SkillError:
        raise
    except (zipfile.BadZipFile, KeyError, ET.ParseError, ValueError, IndexError) as exc:
        raise SkillError(
            f"parser failure: could not parse upstream XLSX workbook: {exc}",
            code=EXIT_SCHEMA_FAILURE,
        ) from exc


def get_ssc_summary(timeout: int) -> dict[str, Any]:
    data = fetch_bytes(
        SSC_DASHBOARD_URL,
        timeout=timeout,
        accept="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,*/*",
        allowed_hosts=SSC_ALLOWED_HOSTS,
    )
    rows = read_xlsx_rows(data, "Dashboard")
    key_figures = []
    top_providers = {"march_2020_by_value": [], "march_2020_by_count": [], "september_2020_by_value": [], "september_2020_by_count": []}
    for row in rows:
        if row.get("C") and row.get("D") and row.get("E") and row.get("C") not in {"Reporting Period", "Table 1: Significant Services Contract Key Figures"}:
            if re.fullmatch(r"\d+(\.\d+)?", row["C"]):
                total_value = parse_finite_float(row["D"], "total_contracts_value")
                contracts_count = int(parse_finite_float(row["E"], "contracts"))
                key_figures.append(
                    {
                        "reporting_period": excel_date(row["C"]),
                        "total_contracts_value": total_value,
                        "contracts": contracts_count,
                    }
                )
        if row.get("B") and row.get("C") and row.get("B") not in {"Value of Contracts", "Table 2a: Top 10 providers March 2020 (by alphabetical order)"}:
            if not row["B"].startswith("Number of Contracts"):
                top_providers["march_2020_by_value"].append(row["B"])
                top_providers["march_2020_by_count"].append(row["C"])
        if row.get("G") and row.get("H") and row.get("G") not in {"Value of Contracts", "Table 2b: Top 10 providers September 2020 (by alphabetical order)"}:
            if not row["G"].startswith("Number of Contracts"):
                top_providers["september_2020_by_value"].append(row["G"])
                top_providers["september_2020_by_count"].append(row["H"])
    if not key_figures and not any(top_providers.values()):
        raise SkillError(
            "source schema error: significant services workbook contained no summary figures",
            code=EXIT_SCHEMA_FAILURE,
        )
    return {
        "kind": "significant_service_contracts_summary",
        "source": "New Zealand Government Procurement",
        "source_url": SSC_DASHBOARD_URL,
        "page_url": SSC_PAGE,
        "key_figures": key_figures,
        "top_providers": {k: v[:10] for k, v in top_providers.items()},
        "caveat": "Public workbook is an aggregate dashboard, not a contract-by-contract register.",
    }


def output_json(data: Any) -> None:
    try:
        print(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False))
    except ValueError as exc:
        raise SkillError(f"source schema error: non-finite JSON value: {exc}", code=EXIT_SCHEMA_FAILURE) from exc


def output_records(data: dict[str, Any], as_json: bool) -> None:
    if as_json:
        output_json(data)
        return
    kind = data.get("kind")
    if kind in {"tenders", "awards"}:
        label = "GETS awards" if kind == "awards" else f"GETS {data.get('status', '')} tenders"
        print(f"{label}: {len(data.get('records', []))} shown")
        for record in data.get("records", []):
            date = record.get("award_date") or record.get("close_date") or record.get("closed_date") or record.get("open_date") or "-"
            print(f"- {record.get('rfx_id')}: {record.get('title')}")
            print(f"  organisation: {record.get('organisation') or '-'} | type: {record.get('tender_type') or '-'} | date: {date}")
            if record.get("url"):
                print(f"  url: {record['url']}")
    elif kind == "tender":
        print(f"{data.get('rfx_id')}: {data.get('title')}")
        print(f"organisation: {data.get('organisation') or '-'} | type: {data.get('tender_type') or '-'}")
        print(f"open: {data.get('open_date') or '-'} | close: {data.get('close_date') or '-'}")
        if data.get("categories"):
            print("categories: " + "; ".join(data["categories"]))
        if data.get("regions"):
            print("regions: " + "; ".join(data["regions"]))
        if data.get("overview"):
            print("\noverview:")
            print(data["overview"])
        print(f"\nsource: {data.get('source_url')}")
    elif kind == "sources":
        print("GETS procurement sources")
        for source in data.get("sources", []):
            print(f"- {source['name']} [{source['type']}]")
            print(f"  {source['url']}")
            if source.get("caveat"):
                print(f"  caveat: {source['caveat']}")
        if data.get("ckan_error"):
            print(f"ckan_error: {data['ckan_error']}")
    elif kind == "significant_service_contracts_summary":
        print("Significant service contracts summary")
        for figure in data.get("key_figures", []):
            print(
                f"- {figure['reporting_period']}: "
                f"{figure['contracts']} contracts, ${figure['total_contracts_value']:,.0f}"
            )
        print(f"caveat: {data.get('caveat')}")


def _require_positive(value: int, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise SkillError(f"invalid input: --{name} must be a positive integer", code=EXIT_INVALID_INPUT)
    return value


def positive_int(raw: str) -> int:
    try:
        value = int(raw)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid positive integer value: {raw!r}") from exc
    if value <= 0:
        raise argparse.ArgumentTypeError(f"must be a positive integer, got {value}")
    return value


def cmd_tenders_list(args: argparse.Namespace) -> None:
    limit = _require_positive(args.limit, "limit")
    page = _require_positive(args.page, "page")
    timeout = _require_positive(args.timeout, "timeout")
    fetch_limit = None if args.keyword else limit
    fallback_from: str | None = None
    if args.status == "open" and page == 1:
        try:
            records = get_open_tenders(fetch_limit, timeout)
            source_url = GETS_RSS_URL
        except SkillError as exc:
            if exc.code != EXIT_BLOCKED:
                raise
            records, source_url = get_status_tenders("open", 1, fetch_limit, timeout)
            fallback_from = GETS_RSS_URL
    else:
        records, source_url = get_status_tenders(args.status, page, fetch_limit, timeout)
    if args.keyword:
        records = filter_records(records, keyword=args.keyword)
    data: dict[str, Any] = {
        "kind": "tenders",
        "source": "GETS",
        "status": args.status,
        "source_url": source_url,
        "page": page,
        "records": records[:limit],
    }
    if fallback_from:
        data["fallback_from"] = fallback_from
    output_records(data, args.json)


def cmd_tenders_search(args: argparse.Namespace) -> None:
    query = args.query.strip()
    if not query:
        raise SkillError("invalid input: search query must not be empty", code=EXIT_INVALID_INPUT)
    limit = _require_positive(args.limit, "limit")
    page = _require_positive(args.page, "page")
    timeout = _require_positive(args.timeout, "timeout")
    records, source_url = get_search_tenders(query, page, limit, timeout)
    data = {
        "kind": "tenders",
        "source": "GETS",
        "status": "search",
        "query": query,
        "source_url": source_url,
        "page": page,
        "records": records,
    }
    output_records(data, args.json)


def cmd_tender_get(args: argparse.Namespace) -> None:
    timeout = _require_positive(args.timeout, "timeout")
    ref = args.ref.strip()
    if not ref:
        raise SkillError("invalid input: RFx ID or URL must not be empty", code=EXIT_INVALID_INPUT)
    if "://" in ref or re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", ref):
        url = validate_allowed_url(ref, GETS_ALLOWED_HOSTS)
    elif re.fullmatch(r"\d+", ref):
        url = f"{GETS_DETAIL_URL}?{urllib.parse.urlencode({'id': ref})}"
    else:
        raise SkillError(
            f"invalid input: expected numeric RFx ID or https://www.gets.govt.nz URL, got {ref!r}",
            code=EXIT_INVALID_INPUT,
        )
    document = fetch_text(url, timeout=timeout, allowed_hosts=GETS_ALLOWED_HOSTS)
    output_records(parse_detail(document, url), args.json)


def cmd_awards(args: argparse.Namespace) -> None:
    pages = _require_positive(args.pages, "pages")
    limit = _require_positive(args.limit, "limit")
    timeout = _require_positive(args.timeout, "timeout")
    records, urls = collect_awards(args.agency, pages, limit, timeout)
    data = {
        "kind": "awards",
        "source": "GETS completed tenders",
        "source_urls": urls,
        "agency": args.agency,
        "records": records,
        "caveat": "GETS completed-tender pages expose award notices but may not include supplier/value fields in public HTML.",
    }
    output_records(data, args.json)


def cmd_datasets_sources(args: argparse.Namespace) -> None:
    timeout = _require_positive(args.timeout, "timeout")
    resources, error = ckan_award_sources(timeout)
    sources = [
        {
            "name": "GETS open tenders RSS",
            "type": "rss",
            "url": GETS_RSS_URL,
            "caveat": "Current open notices only.",
        },
        {
            "name": "GETS current tenders",
            "type": "html",
            "url": build_url("ExternalIndex.htm"),
            "caveat": "Public list table; detailed documents can require registration.",
        },
        {
            "name": "GETS completed tenders",
            "type": "html",
            "url": build_url("ExternalAwardedTenderList.htm"),
            "caveat": "Public completed/award list table.",
        },
        {
            "name": "MBIE procurement open data page",
            "type": "html/csv",
            "url": MBIE_OPEN_DATA_PAGE,
            "caveat": "Publishes GETS award-notice CSVs; MBIE asset host may reject some automated clients with HTTP 403.",
        },
        {
            "name": "Significant service contracts framework",
            "type": "html/xlsx",
            "url": SSC_PAGE,
            "caveat": "Public dashboard is aggregate. Some commercially sensitive content requires RealMe access.",
        },
    ]
    for resource in resources:
        sources.append(
            {
                "name": f"data.govt.nz resource: {resource.get('name')}",
                "type": resource.get("format") or "resource",
                "url": resource.get("url"),
                "resource_id": resource.get("resource_id"),
                "caveat": "Discovered through public CKAN metadata.",
            }
        )
    data = {
        "kind": "sources",
        "source": "GETS and NZ Government Procurement",
        "source_url": CKAN_PACKAGE_URL,
        "sources": sources,
        "ckan_error": error,
    }
    output_records(data, args.json)


def cmd_ssc_summary(args: argparse.Namespace) -> None:
    timeout = _require_positive(args.timeout, "timeout")
    output_records(get_ssc_summary(timeout), args.json)


def add_common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--json", action="store_true", help="print machine-readable JSON")
    parser.add_argument("--timeout", type=positive_int, default=10, help="network timeout in seconds")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Discover New Zealand public procurement notices from GETS and procurement.govt.nz"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    tenders = sub.add_parser("tenders", help="list or search GETS tender notices")
    tenders_sub = tenders.add_subparsers(dest="tenders_command", required=True)
    list_parser = tenders_sub.add_parser("list", help="list GETS tender notices by status")
    list_parser.add_argument("--status", choices=sorted(GETS_STATUS_PATHS), default="open")
    list_parser.add_argument("--keyword", help="filter listed notices by keyword after fetching")
    list_parser.add_argument("--page", type=positive_int, default=1, help="GETS list page for HTML-backed statuses")
    list_parser.add_argument("--limit", type=positive_int, default=10)
    add_common(list_parser)
    list_parser.set_defaults(func=cmd_tenders_list)

    search_parser = tenders_sub.add_parser("search", help="search GETS tender notices")
    search_parser.add_argument("query")
    search_parser.add_argument("--page", type=positive_int, default=1)
    search_parser.add_argument("--limit", type=positive_int, default=10)
    add_common(search_parser)
    search_parser.set_defaults(func=cmd_tenders_search)

    tender = sub.add_parser("tender", help="inspect one GETS tender")
    tender_sub = tender.add_subparsers(dest="tender_command", required=True)
    get_parser = tender_sub.add_parser("get", help="get one tender by RFx ID or URL")
    get_parser.add_argument("ref")
    add_common(get_parser)
    get_parser.set_defaults(func=cmd_tender_get)

    awards = sub.add_parser("awards", help="list recent GETS completed/award notices")
    awards.add_argument("--agency", help="case-insensitive organisation filter")
    awards.add_argument("--pages", type=positive_int, default=3, help="number of completed-tender pages to scan")
    awards.add_argument("--limit", type=positive_int, default=10)
    add_common(awards)
    awards.set_defaults(func=cmd_awards)

    datasets = sub.add_parser("datasets", help="show source datasets")
    datasets_sub = datasets.add_subparsers(dest="datasets_command", required=True)
    sources = datasets_sub.add_parser("sources", help="list source feeds, pages, and downloadable datasets")
    add_common(sources)
    sources.set_defaults(func=cmd_datasets_sources)

    ssc = sub.add_parser("ssc", help="significant service contracts dashboard")
    ssc_sub = ssc.add_subparsers(dest="ssc_command", required=True)
    summary = ssc_sub.add_parser("summary", help="summarise the public significant service contracts dashboard")
    add_common(summary)
    summary.set_defaults(func=cmd_ssc_summary)
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    try:
        args.func(args)
    except SkillError as exc:
        die(str(exc), code=exc.code)
    except ET.ParseError as exc:
        die(f"parser failure: could not parse upstream XML: {exc}", code=EXIT_SCHEMA_FAILURE)
    except zipfile.BadZipFile as exc:
        die(f"parser failure: could not parse upstream XLSX workbook: {exc}", code=EXIT_SCHEMA_FAILURE)


if __name__ == "__main__":
    main()
