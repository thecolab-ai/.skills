#!/usr/bin/env python3
"""Read-only CLI for NZ grant opportunities and Class 4 grant distribution history.

Sources:
- DIA / Granted.govt.nz Class 4 grants CSV published through data.govt.nz CKAN.
- CommunityMatters public fund/opportunity pages, parsed from HTML when reachable.

Standard library only. No login, application submission, browser automation, or mutation.
"""
from __future__ import annotations

import argparse
import csv
import html as html_lib
import io
import json
import pathlib
import re
import sys
import textwrap
import urllib.parse
from datetime import date, datetime, timezone
from html.parser import HTMLParser
from typing import Any, Iterable

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "lib"))
import cli_args  # noqa: E402
import nzfetch  # noqa: E402

CKAN_BASE = "https://catalogue.data.govt.nz"
CKAN_ACTION = CKAN_BASE + "/api/3/action/"
CLASS4_PACKAGE = "class-4-grants-data"
CLASS4_FALLBACK_CSV = (
    CKAN_BASE
    + "/dataset/b6b7f1cc-bfa4-4c7a-81e8-8a03f2983cae/resource/"
    + "06d99ad0-47d6-4591-84c7-8872a4f77da9/download/class-4-grants-dataset-csv.csv"
)
GRANTED_URL = "https://www.granted.govt.nz/"
COMMUNITY_BASE = "https://www.communitymatters.govt.nz"
COMMUNITY_FUNDS_URL = COMMUNITY_BASE + "/"
ALLOWED_HOSTS = {
    "catalogue.data.govt.nz",
    "www.communitymatters.govt.nz",
    "www.granted.govt.nz",
}
UA = "nz-grants-skill/1.0 (+https://github.com/thecolab-ai/.skills)"
DEFAULT_TIMEOUT = 20
MAX_LIMIT = 200

# DIA renamed the amount columns in 2026. Output keeps the earlier names, so each
# maps to the header names the CSV has used, checked in order.
AMOUNT_COLUMNS = {
    "Amount_Requested_Final": ("Amount_Requested_Final", "Amount_Requested"),
    "Amount_Granted_Final": ("Amount_Granted_Final", "Amount_Granted"),
    "Amount_Refunded_Clean": ("Amount_Refunded_Clean", "Amount_Refunded"),
}
# CSV columns each class4 filter reads; any one of a group is enough.
FILTER_COLUMNS = {
    "period": ("Date_of_Accept/Decline", "Year_of_Accept/Decline", "Year"),
    "recipient": ("Final_Organisation_Name", "Organisation_Name"),
    "tla": ("Territorial_Local_Authority",),
    "funder": ("Society_Name",),
    "status": ("Status",),
}


class UpstreamUnavailable(RuntimeError):
    """Transport failure: the source could not be reached (exit 5)."""

    exit_code = 5
    error = "upstream_unavailable"

    @property
    def retry_after(self) -> str | None:
        """What the source asked for on this fetch, also when its later reply was no use."""
        return getattr(self.__cause__, "retry_after", None) or self.earlier

    def __init__(self, *args: object) -> None:
        super().__init__(*args)
        self.earlier = nzfetch.earlier_wait()


class UpstreamBlocked(UpstreamUnavailable):
    """The source answered with a block, challenge or rate limit (exit 4)."""

    exit_code = 4
    error = "blocked"


class SourceSchemaError(UpstreamUnavailable):
    """The source answered but not in the expected shape (exit 6)."""

    exit_code = 6
    error = "source_schema_changed"


def die(message: str, code: int = 1) -> None:
    print(f"nz-grants: {message}", file=sys.stderr)
    raise SystemExit(code)


ACCEPT_HEADER = "text/html,application/json,text/csv,application/csv,*/*;q=0.8"


def fetch_bytes(url: str, timeout: int = DEFAULT_TIMEOUT, *, expect_json: bool = False) -> bytes:
    try:
        body, _content_type, _final_url = nzfetch.fetch_bytes(
            url,
            timeout=timeout,
            accept=ACCEPT_HEADER,
            headers={"Accept-Language": "en-NZ,en;q=0.9"},
            expect_json=expect_json,
            allowed_hosts=ALLOWED_HOSTS,
        )
        return body
    except nzfetch.Blocked as exc:
        raise UpstreamBlocked(f"blocked fetching {url}: {nzfetch.error_text(exc)}") from exc
    except nzfetch.FetchError as exc:
        raise UpstreamUnavailable(nzfetch.error_text(exc)) from exc


def fetch_text(url: str, timeout: int = DEFAULT_TIMEOUT) -> str:
    return fetch_bytes(url, timeout=timeout, expect_json=False).decode("utf-8", "replace")


def fetch_json(url: str, timeout: int = DEFAULT_TIMEOUT) -> dict[str, Any]:
    raw = fetch_bytes(url, timeout=timeout, expect_json=True).decode("utf-8", "replace")
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        exc.retry_after = nzfetch.earlier_wait()
        raise SourceSchemaError(f"invalid JSON from {url}: {nzfetch.error_text(exc)}") from exc


def ckan(action: str, params: dict[str, Any], timeout: int = DEFAULT_TIMEOUT) -> dict[str, Any]:
    query = urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
    url = CKAN_ACTION + action + ("?" + query if query else "")
    data = fetch_json(url, timeout=timeout)
    if not data.get("success"):
        raise UpstreamUnavailable(f"CKAN {action} returned success=false: {data.get('error')}")
    return {"source_url": url, "result": data.get("result") or {}}


def class4_csv_url(timeout: int = DEFAULT_TIMEOUT) -> tuple[str, list[dict[str, Any]], str | None]:
    """Return the best current Class 4 CSV resource URL and package resources."""
    package_url = None
    resources: list[dict[str, Any]] = []
    try:
        data = ckan("package_show", {"id": CLASS4_PACKAGE}, timeout=timeout)
        package_url = data["source_url"]
        resources = data["result"].get("resources") or []
        csv_resources = [
            r for r in resources
            if (r.get("format") or "").lower() == "csv" or str(r.get("url") or "").lower().endswith(".csv")
        ]
        if csv_resources:
            csv_resources.sort(key=lambda r: (r.get("last_modified") or r.get("created") or "", r.get("name") or ""), reverse=True)
            return str(csv_resources[0].get("url") or CLASS4_FALLBACK_CSV), resources, package_url
    except UpstreamUnavailable as exc:
        # The fallback file is on the same host, so a wait it asked for applies to that too.
        if exc.retry_after:
            raise
    return CLASS4_FALLBACK_CSV, resources, package_url


def amount_columns(fieldnames: Iterable[str]) -> dict[str, str]:
    """Map each output amount name to its CSV column, or fail: a missing one is not $0."""
    present = set(fieldnames)
    found = {
        name: next((header for header in headers if header in present), None)
        for name, headers in AMOUNT_COLUMNS.items()
    }
    missing = [" or ".join(AMOUNT_COLUMNS[name]) for name, header in found.items() if header is None]
    if missing:
        raise SourceSchemaError(f"source schema: Class 4 CSV has no amount column {'; '.join(missing)}")
    return {name: header for name, header in found.items() if header}


def unreadable_amounts(row: dict[str, str]) -> int:
    """Count amounts that are neither blank nor a number money() can read."""
    return sum(
        money(row.get(name)) is None and not amount_is_blank(row.get(name))
        for name in AMOUNT_COLUMNS
    )


def decision_date(row: dict[str, str]) -> str:
    """Return the accept/decline date as YYYY-MM-DD, or '' when absent, invalid or in the future."""
    text = str(row.get("Date_of_Accept/Decline") or "").strip()
    match = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})\b", text)
    parts = (match[3], match[2], match[1]) if match else text[:10].split("-")
    try:
        value = date(*map(int, parts))
    except (TypeError, ValueError):
        return ""
    return value.isoformat() if value <= date.today() else ""


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def csv_rows(url: str | None = None, timeout: int = 90, filters: Iterable[str] = ()) -> Iterable[dict[str, str]]:
    if not url:
        url, _, _ = class4_csv_url(timeout=min(timeout, DEFAULT_TIMEOUT))
    try:
        body, _content_type, _final_url = nzfetch.fetch_bytes(
            url,
            timeout=timeout,
            accept=ACCEPT_HEADER,
            headers={"Accept-Language": "en-NZ,en;q=0.9"},
            expect_json=False,
            allowed_hosts=ALLOWED_HOSTS,
        )
    except nzfetch.Blocked as exc:
        raise UpstreamBlocked(f"blocked downloading Class 4 CSV: {nzfetch.error_text(exc)}") from exc
    except nzfetch.FetchError as exc:
        raise UpstreamUnavailable(f"error downloading Class 4 CSV: {nzfetch.error_text(exc)}") from exc
    text = body.decode("utf-8-sig", "replace")
    # Error pages and JSON responses can parse as CSV, even when the fetch succeeds.
    content = text.lstrip()
    if not content or content.startswith(("<", "{", "[")):
        raise SourceSchemaError("source schema: expected Class 4 CSV data")
    try:
        reader = csv.DictReader(io.StringIO(text), strict=True)
        fieldnames = [name.strip() for name in reader.fieldnames or ()]
        reader.fieldnames = fieldnames
        amounts = amount_columns(fieldnames)
        for name in filters:
            if not set(FILTER_COLUMNS[name]) & set(fieldnames):
                raise SourceSchemaError(
                    f"source schema: Class 4 CSV has no {' or '.join(FILTER_COLUMNS[name])} column for --{name}"
                )
        for row in reader:
            # A cell that is missing, not just empty, means the file was cut off: its amounts are unknown, not zero.
            if None in row or None in row.values():
                raise SourceSchemaError(f"source schema: line {reader.line_num} of the Class 4 CSV is incomplete, so part of the file is missing")
            yield {**row, **{name: row[header] for name, header in amounts.items()}}
        if not text.endswith("\n"):
            raise SourceSchemaError("source schema: the Class 4 CSV stops part-way through a line, so part of the file is missing")
    except csv.Error as exc:
        raise SourceSchemaError(f"source schema: invalid Class 4 CSV: {exc}") from exc


def norm(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "").strip()).lower()


# The source leaves some amounts empty and writes NULL in 2,271 refund cells:
# both mean "not stated". Any other text that is not a plain number (N/A, NaN,
# Infinity, NZD12) is unreadable.
BLANK_AMOUNTS = {"", "null"}
# Commas count only as thousands separators: "1,2,3" and "1 2" are not amounts.
AMOUNT_TEXT = re.compile(r"(-?)(?:\$ ?)?(-?)([1-9][0-9]{0,2}(?:,[0-9]{3})+(?:\.[0-9]*)?|[0-9]+(?:\.[0-9]*)?|\.[0-9]+)")
MAX_AMOUNT = 1e12  # Far above any grant; larger text is a data error, or infinity.


def money(value: Any) -> float | None:
    """Return a source amount, or None when it is blank or unreadable: never a guessed $0."""
    match = AMOUNT_TEXT.fullmatch(str(value or "").strip())
    if not match or (match[1] and match[2]):
        return None
    amount = float(match[3].replace(",", ""))
    if amount > MAX_AMOUNT:
        return None
    return -amount if amount and (match[1] or match[2]) else amount


def amount_is_blank(value: Any) -> bool:
    return re.sub(r"[$,\s]", "", str(value or "")).lower() in BLANK_AMOUNTS


def add_amount(total: float | None, value: Any) -> float | None:
    """Add a readable amount to a running total; blank and unreadable ones add nothing."""
    amount = money(value)
    if amount is None:
        return total
    return amount if total is None else total + amount


def total_out(total: float | None, rows: int) -> float | None:
    """Round a total; None when the rows it covers held no readable amount."""
    if total is None:
        return None if rows else 0.0
    return round(total, 2)


def parse_date(value: Any) -> tuple[int | None, int | None]:
    text = str(value or "").strip()
    # Handles YYYY-MM-DD, DD/MM/YYYY, DD-MM-YYYY and similar source variants.
    m = re.search(r"(20\d{2})[-/](\d{1,2})[-/](\d{1,2})", text)
    if m:
        return int(m.group(1)), int(m.group(2))
    m = re.search(r"(\d{1,2})[-/](\d{1,2})[-/](20\d{2})", text)
    if m:
        return int(m.group(3)), int(m.group(2))
    return None, None


def validate_period(period: str | None) -> tuple[int, int] | None:
    if not period:
        return None
    m = re.fullmatch(r"(20\d{2})-H([12])", period.strip(), flags=re.I)
    if not m:
        raise ValueError("--period must look like 2024-H1 or 2024-H2")
    return int(m.group(1)), int(m.group(2))


def period_matches(row: dict[str, str], period: str | None) -> bool:
    parsed = validate_period(period)
    if parsed is None:
        return True
    want_year, want_half = parsed
    year, month = parse_date(row.get("Date_of_Accept/Decline"))
    if year is None:
        year_text = row.get("Year_of_Accept/Decline") or row.get("Year") or ""
        if str(want_year) != str(year_text).strip():
            return False
        return True  # old rows without dates cannot be split further; include matching year rows.
    half = 1 if (month or 1) <= 6 else 2
    return year == want_year and half == want_half


def clean_class4_row(row: dict[str, str]) -> dict[str, Any]:
    out: dict[str, Any] = dict(row)
    for field in AMOUNT_COLUMNS:
        if field in row:
            out[field + "_Number"] = money(row[field])
    year, month = parse_date(row.get("Date_of_Accept/Decline"))
    if year and month:
        out["Period"] = f"{year}-H{1 if month <= 6 else 2}"
    return out


def class4_match(row: dict[str, str], args: argparse.Namespace) -> bool:
    if not period_matches(row, args.period):
        return False
    if args.recipient and norm(args.recipient) not in norm(row.get("Final_Organisation_Name") or row.get("Organisation_Name")):
        return False
    if args.tla and norm(args.tla) not in norm(row.get("Territorial_Local_Authority")):
        return False
    if args.funder and norm(args.funder) not in norm(row.get("Society_Name")):
        return False
    if args.status and norm(args.status) != norm(row.get("Status")):
        return False
    if args.query and norm(args.query) not in norm(" ".join(str(v) for v in row.values())):
        return False
    return True


def command_class4(args: argparse.Namespace) -> dict[str, Any]:
    validate_period(args.period)
    csv_url, resources, package_url = class4_csv_url(timeout=args.timeout)
    records: list[dict[str, Any]] = []
    scanned = matched = accepted = declined = unreadable = 0
    latest = ""
    retrieved_at = utc_now()
    filters = [name for name in FILTER_COLUMNS if getattr(args, name, None)]
    total_requested: float | None = None
    total_granted: float | None = None
    total_refunded: float | None = None
    for row in csv_rows(url=csv_url, timeout=max(args.timeout, 60), filters=filters):
        scanned += 1
        latest = max(latest, decision_date(row))
        if not class4_match(row, args):
            continue
        matched += 1
        status = norm(row.get("Status"))
        if status == "accepted":
            accepted += 1
        elif status == "declined":
            declined += 1
        unreadable += unreadable_amounts(row)
        total_requested = add_amount(total_requested, row.get("Amount_Requested_Final"))
        total_granted = add_amount(total_granted, row.get("Amount_Granted_Final"))
        total_refunded = add_amount(total_refunded, row.get("Amount_Refunded_Clean"))
        if len(records) < args.limit:
            records.append(clean_class4_row(row))
    if not scanned:
        raise SourceSchemaError("source schema: Class 4 CSV has a header but no rows")
    if unreadable:
        print(f"nz-grants: warning: {unreadable} amounts could not be read and are left out of the totals", file=sys.stderr)
    return {
        "kind": "class4_grants",
        "source": "DIA / Granted.govt.nz Class 4 grants CSV via data.govt.nz",
        "source_url": csv_url,
        "package_url": package_url,
        "granted_url": GRANTED_URL,
        "retrieved_at": retrieved_at,
        "latest_data": latest or None,
        "filters": {k: getattr(args, k) for k in ("period", "recipient", "tla", "funder", "status", "query") if getattr(args, k, None)},
        "scanned": scanned,
        "matched": matched,
        "returned": len(records),
        "accepted": accepted,
        "declined": declined,
        "unreadable_amounts": unreadable,
        "totals": {
            "requested": total_out(total_requested, matched),
            "granted": total_out(total_granted, matched),
            "refunded": total_out(total_refunded, matched),
        },
        "resources": [resource_summary(r) for r in resources],
        "records": records,
    }


def resource_summary(resource: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": resource.get("id"),
        "name": resource.get("name"),
        "format": resource.get("format"),
        "url": resource.get("url"),
        "last_modified": resource.get("last_modified") or resource.get("created"),
    }


class LinkTextParser(HTMLParser):
    # Site chrome is any <nav>, any element carrying an explicit chrome landmark
    # role (banner, contentinfo, navigation), plus a role-less <header>/<footer>
    # that belongs to the page rather than to a piece of content. Per HTML5
    # sectioning, a header/footer inside <article>, <section>, <main> or <aside>
    # (or an element with a content landmark role) is that content's own header
    # (e.g. a fund card's <article><header><h3><a>), so it is not chrome. An
    # explicit ARIA landmark role always wins over that nesting rule, because a
    # CMS may wrap the page banner and footer in a generic layout <section>.
    _content_tags = {"article", "section", "main", "aside"}
    _scope_tags = _content_tags | {"nav", "header", "footer"}
    _chrome_roles = {"banner", "contentinfo", "navigation"}
    _content_roles = {"main", "article", "region", "complementary"}
    _void_tags = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}

    def __init__(self, *, include_navigation: bool = True) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[dict[str, str]] = []
        self._href: str | None = None
        self._text: list[str] = []
        self._title_parts: list[str] = []
        self.title: str | None = None
        self._in_title = False
        self._skip = 0
        self._include_navigation = include_navigation
        # Open scoping elements as (tag, is_chrome, is_content) triples. Elements
        # sharing a tag name with an open role-bearing scope are tracked as
        # neutral entries so their end tags cannot close that scope early.
        self._scopes: list[tuple[str, bool, bool]] = []
        self.text_parts: list[str] = []

    def _open_scope(self, tag: str, attr: dict[str, str | None]) -> None:
        if tag in self._void_tags:
            return
        roles = set((attr.get("role") or "").lower().split())
        in_content = any(content for _name, _chrome, content in self._scopes)
        if roles & self._chrome_roles:
            self._scopes.append((tag, True, False))
        elif roles & self._content_roles:
            self._scopes.append((tag, False, True))
        elif tag in self._scope_tags:
            chrome = tag == "nav" or (tag in {"header", "footer"} and not in_content)
            self._scopes.append((tag, chrome, tag in self._content_tags))
        elif any(name == tag for name, _chrome, _content in self._scopes):
            self._scopes.append((tag, False, False))

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr = dict(attrs)
        if tag in {"script", "style", "svg", "noscript"}:
            self._skip += 1
        if tag == "title":
            self._in_title = True
            self._title_parts = []
        self._open_scope(tag, attr)
        if tag == "a":
            self._href = attr.get("href") if self._include_navigation or not self._in_chrome() else None
            self._text = []
        if tag in {"p", "li", "h1", "h2", "h3", "br"} and not self._skip:
            self.text_parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "svg", "noscript"} and self._skip:
            self._skip -= 1
        # Close the nearest open scope of this name; a stray end tag is ignored.
        for index in range(len(self._scopes) - 1, -1, -1):
            if self._scopes[index][0] == tag:
                del self._scopes[index:]
                break
        if tag == "title":
            self._in_title = False
            title = " ".join("".join(self._title_parts).split())
            if title:
                self.title = title
        if tag == "a" and self._href is not None:
            label = " ".join("".join(self._text).split())
            if self._href.strip() and label:
                self.links.append({"href": self._href, "text": label})
            self._href = None
            self._text = []
        if tag in {"p", "li", "h1", "h2", "h3"} and not self._skip:
            self.text_parts.append("\n")

    def _in_chrome(self) -> bool:
        return any(chrome for _name, chrome, _content in self._scopes)

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self._title_parts.append(data)
        if self._href is not None:
            self._text.append(data)
        if not self._skip:
            text = " ".join(data.split())
            if text:
                self.text_parts.append(text + " ")

    def readable_text(self) -> str:
        lines = [" ".join(line.split()) for line in "".join(self.text_parts).splitlines()]
        return "\n".join(line for line in lines if line)


def slug_from_url(url: str) -> str:
    path = urllib.parse.urlparse(url).path.strip("/")
    if not path:
        return ""
    return path.split("/")[-1]


NON_FUND_PATH_MARKERS = (
    "__data",
    "_design",
    "wp-content",
    "privacy",
    "contact",
    "accessibility",
    "complaints",
    "logging-into",
    "ask-us",
    "grant-recipient-information",
    "important-dia-funding-dates",
    "financial-requirements",
    "how-we-can-help",
    "results-reports",
    "budgets",
    "quotes",
    "kiwaha",
    "fundholders",
    "statement-of-intent",
    "committee-allocations",
)
LISTING_NAME_RE = re.compile(
    r"(?:(?:latest|upcoming|recent) )?"
    r"(?:(?:funding|funds?|grants?|community) )?"
    r"(?:news(?: and events)?|events(?: and news| calendar)?|blog|calendar|sitemap|search|"
    r"faqs?|announcements|updates|login|logout)"
)
FUND_KEYWORD_RE = re.compile(r"\b(?:funds?|grants?|schemes?|scholarships?|fellowships?|trusts?)\b", re.I)


def is_listing_name(value: str) -> bool:
    words = re.findall(r"[^\W_]+", value.casefold())
    return bool(LISTING_NAME_RE.fullmatch(" ".join(words)))


def looks_like_fund_link(item: dict[str, str]) -> bool:
    href = (item.get("href") or "").strip()
    text = item.get("text") or ""
    if not href or href.startswith(("#", "mailto:", "tel:", "javascript:")):
        return False
    url = urllib.parse.urljoin(COMMUNITY_FUNDS_URL, href)
    parsed = urllib.parse.urlparse(url)
    path = parsed.path.lower().strip("/")
    if not path or any(skip in path for skip in NON_FUND_PATH_MARKERS):
        return False
    if is_listing_name(text) or any(is_listing_name(segment) for segment in path.split("/")):
        return False
    hay = path + " " + text
    return (
        bool(FUND_KEYWORD_RE.search(hay))
        and parsed.scheme == "https"
        and (parsed.hostname or "").lower() == "www.communitymatters.govt.nz"
    )


def normalise_fund_link(item: dict[str, str]) -> dict[str, Any]:
    url = urllib.parse.urljoin(COMMUNITY_FUNDS_URL, item["href"])
    return {
        "title": item["text"],
        "slug": slug_from_url(url),
        "source_url": url,
        "provider": "CommunityMatters / Department of Internal Affairs",
    }


def extract_meta(html: str, name: str) -> str | None:
    m = re.search(rf'<meta[^>]+(?:name|property)=["\']{re.escape(name)}["\'][^>]+content=["\']([^"\']*)', html, flags=re.I)
    if not m:
        m = re.search(rf'<meta[^>]+content=["\']([^"\']*)["\'][^>]+(?:name|property)=["\']{re.escape(name)}["\']', html, flags=re.I)
    return html_lib.unescape(m.group(1)) if m else None


def command_funds(args: argparse.Namespace) -> dict[str, Any]:
    page = fetch_text(COMMUNITY_FUNDS_URL, timeout=args.timeout)
    parser = LinkTextParser(include_navigation=False)
    parser.feed(page)
    parser.close()
    records: list[dict[str, Any]] = []
    seen: set[str] = set()
    for link in parser.links:
        if not looks_like_fund_link(link):
            continue
        item = normalise_fund_link(link)
        key = item["source_url"].rstrip("/")
        if key in seen:
            continue
        seen.add(key)
        records.append(item)
        if len(records) >= args.limit:
            break
    if not records:
        # The page answered (HTTP 200) but holds no fund links: a maintenance or
        # error page, or a changed layout. That is a source-schema failure, not
        # a transport outage, and must never read as an empty healthy listing.
        raise SourceSchemaError(
            f"source schema changed: no CommunityMatters fund links found at {COMMUNITY_FUNDS_URL}"
        )
    return {
        "kind": "fund_opportunities",
        "source": "CommunityMatters public funds page",
        "source_url": COMMUNITY_FUNDS_URL,
        "count": len(records),
        "records": records,
    }


def command_fund_get(args: argparse.Namespace) -> dict[str, Any]:
    slug = args.slug_or_url.strip()
    if slug.startswith("http://") or slug.startswith("https://"):
        url = slug
    else:
        path = slug.strip("/")
        if not path or ".." in path.split("/"):
            raise ValueError("fund slug must be a non-empty Community Matters page slug")
        url = urllib.parse.urljoin(COMMUNITY_BASE + "/", path)
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or (parsed.hostname or "").lower() != "www.communitymatters.govt.nz":
        raise ValueError("fund URL must use the declared Community Matters HTTPS host")
    page = fetch_text(url, timeout=args.timeout)
    parser = LinkTextParser()
    parser.feed(page)
    parser.close()
    title = extract_meta(page, "og:title") or parser.title
    description = extract_meta(page, "description") or extract_meta(page, "og:description")
    text = parser.readable_text()
    if args.max_chars and len(text) > args.max_chars:
        text = text[: args.max_chars].rsplit("\n", 1)[0] + "\n…"
    application_links = []
    for link in parser.links:
        hay = (link.get("text", "") + " " + link.get("href", "")).lower()
        if any(word in hay for word in ("apply", "application", "guidelines", "criteria", "form")):
            application_links.append({"text": link["text"], "url": urllib.parse.urljoin(url, link["href"])})
    return {
        "kind": "fund_opportunity",
        "source": "CommunityMatters public fund page",
        "source_url": url,
        "slug": slug_from_url(url),
        "title": title,
        "description": description,
        "application_links": application_links[:20],
        "text": text,
    }


def print_class4(data: dict[str, Any]) -> None:
    granted = data["totals"]["granted"]
    print(
        f"Class 4 grants: {data['matched']:,} matched from {data['scanned']:,} rows; "
        f"granted {'unknown' if granted is None else f'${granted:,.2f}'}"
    )
    print(f"Latest decision in the source: {data['latest_data'] or 'unknown'} | source: {data['source_url']}")
    for row in data.get("records", []):
        print(
            "- "
            + f"{row.get('Period') or row.get('Year_of_Accept/Decline')} | {row.get('Status')} | "
            + f"{row.get('Society_Name')} -> {row.get('Final_Organisation_Name') or row.get('Organisation_Name')} | "
            + f"{row.get('Amount_Granted_Final')} | {row.get('Territorial_Local_Authority')}, {row.get('Region')}"
        )


def print_funds(data: dict[str, Any]) -> None:
    print(f"CommunityMatters funds: {data['count']} shown")
    for item in data.get("records", []):
        print(f"- {item['title']} ({item['slug']}): {item['source_url']}")


def print_fund(data: dict[str, Any]) -> None:
    print(data.get("title") or data["source_url"])
    if data.get("description"):
        print("\n" + textwrap.fill(data["description"], width=100))
    print(f"\nSource: {data['source_url']}")
    if data.get("application_links"):
        print("\nApplication/guidance links:")
        for link in data["application_links"]:
            print(f"- {link['text']}: {link['url']}")
    print("\n" + (data.get("text") or "No readable text found."))


def emit(data: dict[str, Any], json_flag: bool, human) -> None:
    if json_flag:
        print(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False))
    else:
        human(data)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Query NZ grant opportunities and Class 4 grant distribution history.")
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT, help="network timeout seconds (default: 20)")
    sub = parser.add_subparsers(dest="command", required=True)

    class4 = sub.add_parser("class4", help="filter DIA / Granted.govt.nz Class 4 grant distribution rows")
    class4.add_argument("--period", help="half-year period such as 2024-H1 or 2024-H2")
    class4.add_argument("--recipient", help="recipient/final organisation contains")
    class4.add_argument("--tla", help="territorial local authority contains")
    class4.add_argument("--funder", help="Class 4 society/funder contains")
    class4.add_argument("--status", choices=["Accepted", "Declined"], help="application status")
    class4.add_argument("--query", help="case-insensitive text search across source row fields")
    class4.add_argument("--limit", type=int, default=20, help="max records returned, up to 200")
    class4.add_argument("--json", action="store_true", help="print machine-readable JSON")
    class4.set_defaults(func=command_class4, human=print_class4)

    funds = sub.add_parser("funds", help="list CommunityMatters public fund/opportunity pages")
    funds.add_argument("--limit", type=int, default=50, help="max opportunities returned, up to 200")
    funds.add_argument("--json", action="store_true", help="print machine-readable JSON")
    funds.set_defaults(func=command_funds, human=print_funds)

    fund = sub.add_parser("fund", help="inspect one CommunityMatters public fund/opportunity page")
    fund_sub = fund.add_subparsers(dest="fund_command", required=True)
    get = fund_sub.add_parser("get", help="fetch a fund page by slug or URL")
    get.add_argument("slug_or_url", help="fund slug, funds/<slug>, or full CommunityMatters URL")
    get.add_argument("--max-chars", type=int, default=6000, help="maximum readable page text characters")
    get.add_argument("--json", action="store_true", help="print machine-readable JSON")
    get.set_defaults(func=command_fund_get, human=print_fund)

    args = cli_args.parse(parser, argv)
    if getattr(args, "limit", 1) < 1:
        die("--limit must be >= 1")
    if getattr(args, "limit", 1) > MAX_LIMIT:
        args.limit = MAX_LIMIT
    if args.timeout < 1:
        die("--timeout must be >= 1")
    try:
        data = args.func(args)
        emit(data, getattr(args, "json", False), args.human)
        return 0
    except ValueError as exc:
        print(f"nz-grants: {exc}", file=sys.stderr)
        return 1
    except UpstreamUnavailable as exc:
        payload = {"error": exc.error, "message": str(exc)}
        if exc.exit_code == 4:
            payload["blocked"] = True
        wait = exc.retry_after
        if wait:
            payload["retry_after"] = wait
        if getattr(args, "json", False):
            print(json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False), file=sys.stderr)
        else:
            label = {4: "Blocked", 6: "Source schema changed"}.get(exc.exit_code, "Upstream unavailable")
            print(f"{label}: {nzfetch.error_text(exc)}", file=sys.stderr)
        return exc.exit_code


if __name__ == "__main__":
    sys.exit(main())
