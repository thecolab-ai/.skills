"""Parse Education Review Office institution pages with section provenance."""
from __future__ import annotations

import math
import re
import sys
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote_plus, urljoin, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

ALLOWED_HOSTS = {"ero.govt.nz", "www.ero.govt.nz"}
REPORTS_API_URL = "https://www.ero.govt.nz/api/ReportsApi/GetReports"
# Blocks that only list or link to other reports; they are never reports.
LISTING_HEADING = re.compile(r"^(?:other|past|previous|earlier|older) reports?$|^reports for ", re.IGNORECASE)
# Page-maintenance footer ("Print Page updated: 12:21AM 28 September 2026"),
# which is not a report publication date.
PAGE_UPDATED = re.compile(
    r"\bpage\s+updated:?\s*(?:\d{1,2}:\d{2}\s*[ap]\.?m\.?\s+)?\d{1,2}\s+[a-z]+\s+\d{4}",
    re.IGNORECASE,
)
IGNORED_TAGS = {"nav", "footer", "script", "style", "form"}
VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
SCHOOL_ID_DIGITS_RE = re.compile(r"^[0-9]+$")
INSTITUTION_URL_RE = re.compile(
    r"^(?:https?://(?:www\.)?ero\.govt\.nz)?/institution/([0-9]+)(?:[/?#]|$)",
    re.IGNORECASE,
)
REPORT_ID_RE = re.compile(r"^([0-9]+)/(?:[0-9]{4}-[0-9]{2}-[0-9]{2}|date-unknown):[^\s/]*$")
BLOCK_TITLE_OR_HEADING = re.compile(
    r"^(?:access\s+denied|403\s+forbidden|forbidden|request\s+blocked|security\s+check|"
    r"attention\s+required|just\s+a\s+moment|verify\s+you\s+are\s+human|"
    r"bot\s+verification|captcha(?:\s+(?:challenge|verification|required))?)\b"
    r"|\b(?:access\s+denied|attention\s+required!\s*\|\s*cloudflare|"
    r"captcha\s+(?:challenge|verification|required)|"
    r"please\s+verify\s+you\s+are\s+human)\b",
    re.IGNORECASE,
)
BLOCK_INTERSTITIAL = re.compile(
    r"\b(?:access\s+denied|you\s+don['’]t\s+have\s+permission\s+to\s+access|"
    r"you\s+do\s+not\s+have\s+permission\s+to\s+access|"
    r"complete\s+(?:the\s+)?captcha|solve\s+(?:the\s+)?captcha|"
    r"verify\s+you\s+are\s+human|verifying\s+you\s+are\s+human|"
    r"checking\s+your\s+browser|enable\s+javascript\s+and\s+cookies\s+to\s+continue|"
    r"request\s+unsuccessful|cf-browser-verification|incapsula|awswaf)\b",
    re.IGNORECASE,
)
WAF_SHELL_MARKER = re.compile(
    r"_incapsula_resource|cf-browser-verification|cf-chl-|cf_chl_|token\.awswaf\.com|gokuprops",
    re.IGNORECASE,
)


class Extract(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.depth = 0
        self.heading = None
        self.heading_parts = []
        self.sections = []
        self.current = None
        self.links = []
        self.active_link = None
        self.ignored = []
        self.in_title = False
        self.title_parts = []
        self.page_text_parts = []

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag in VOID_TAGS:
            if not self.ignored and tag == "br" and self.current:
                self.current["parts"].append("\n")
            return
        if tag in IGNORED_TAGS:
            self.ignored.append(tag)
            return
        if self.ignored:
            return
        if tag == "title":
            self.in_title = True
            return
        self.depth += 1
        attributes = dict(attrs)
        if tag in {"h1", "h2", "h3", "h4", "h5"}:
            self.heading = (tag, self.depth)
            self.heading_parts = []
        if tag == "a" and attributes.get("href"):
            self.active_link = {"href": attributes["href"], "depth": self.depth, "parts": []}
        if tag in {"p", "li", "br", "tr"} and self.current:
            self.current["parts"].append("\n")

    def handle_data(self, data):
        if self.in_title:
            self.title_parts.append(data)
            return
        if "script" not in self.ignored and "style" not in self.ignored:
            self.page_text_parts.append(data)
        if self.ignored:
            return
        if self.heading:
            self.heading_parts.append(data)
        elif self.current:
            self.current["parts"].append(data)
        if self.active_link:
            self.active_link["parts"].append(data)

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in VOID_TAGS:
            return
        if self.ignored:
            if tag in self.ignored:
                for idx in range(len(self.ignored) - 1, -1, -1):
                    if self.ignored[idx] == tag:
                        del self.ignored[idx:]
                        break
            return
        if tag == "title":
            self.in_title = False
            return
        if tag == "a" and self.active_link:
            self.links.append([self.active_link["href"], "".join(self.active_link["parts"])])
            self.active_link = None
        if self.heading and self.heading[0] == tag:
            title = " ".join("".join(self.heading_parts).split())
            if title:
                self.current = {"level": int(tag[1]), "heading": title, "parts": []}
                self.sections.append(self.current)
            self.heading = None
            self.heading_parts = []
        self.depth = max(0, self.depth - 1)

    def handle_startendtag(self, tag, attrs):
        tag = tag.lower()
        self.handle_starttag(tag, attrs)
        if tag not in VOID_TAGS:
            self.handle_endtag(tag)


def _institution_title(title, url):
    title = " ".join(title.split())
    if title and not re.match(r"^(?:view|read)\b", title, re.IGNORECASE):
        return title
    slug = urlparse(url).path.rstrip("/").rsplit("/", 1)[-1]
    return " ".join(part.capitalize() for part in slug.split("-") if part)


def _is_access_challenge(html, parser, links, sections):
    if links:
        return False
    title = " ".join("".join(parser.title_parts).split())
    page_text = " ".join("".join(parser.page_text_parts).split())
    title_blocked = bool(title and BLOCK_TITLE_OR_HEADING.search(title))
    all_headings_blocked = bool(sections) and all(BLOCK_TITLE_OR_HEADING.search(s["heading"]) for s in sections)
    has_real_sections = bool(sections) and not all_headings_blocked
    if has_real_sections:
        return title_blocked and not report_sections({"sections": sections})
    if title_blocked or all_headings_blocked:
        return True
    if BLOCK_INTERSTITIAL.search(page_text):
        return True
    return bool(WAF_SHELL_MARKER.search(html[:6000]))


def parse_page(html, source_url, retrieved_at):
    if not isinstance(html, str) or not html.strip():
        raise ValueError("ERO page contained no recognisable institutions or report sections")
    parser = Extract()
    parser.feed(html)
    parser.close()
    host = urlparse(source_url).hostname
    links = {}
    link_scores = {}
    for href, title in parser.links:
        url = urljoin(source_url, href)
        title = " ".join(title.split())
        generic = not title or bool(re.match(r"^(?:view|read)\b", title, re.IGNORECASE))
        if urlparse(url).hostname == host and re.search(r"/institution/\d+", url):
            candidate = {"title": _institution_title(title, url), "source_url": url, "retrieved_at": retrieved_at}
            score = 0 if generic else 1
            if score > link_scores.get(url, -1):
                links[url] = candidate
                link_scores[url] = score
    sections = []
    for index, section in enumerate(parser.sections):
        text = " ".join("".join(section["parts"]).split())
        sections.append(
            {
                "section_index": index,
                "heading": section["heading"],
                "level": section["level"],
                "text": text,
                "source_url": source_url,
                "retrieved_at": retrieved_at,
                "provenance": {"format": "html", "section_heading": section["heading"], "section_index": index},
            }
        )
    if _is_access_challenge(html, parser, links, sections):
        raise nzfetch.Blocked("ERO source returned an access challenge")
    if not sections and not links:
        raise ValueError("ERO page contained no recognisable institutions or report sections")
    return {"institutions": list(links.values()), "sections": sections}


def _reject_non_finite(value):
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError("ERO reports index returned non-finite numeric values")
    if isinstance(value, dict):
        for item in value.values():
            _reject_non_finite(item)
    elif isinstance(value, list):
        for item in value:
            _reject_non_finite(item)


def school_id(value):
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None
    if SCHOOL_ID_DIGITS_RE.fullmatch(text):
        return text
    match = INSTITUTION_URL_RE.match(text)
    if match:
        return match.group(1)
    match = REPORT_ID_RE.match(text)
    if match:
        return match.group(1)
    return None


def fetch_reports_index(search_term, *, page_number=1, page_size=100, timeout=10):
    url = (
        f"{REPORTS_API_URL}?searchTerm={quote_plus(search_term)}"
        f"&pageNumber={page_number}&pageSize={page_size}"
    )
    payload = nzfetch.fetch_json(url, timeout=timeout, allowed_hosts=ALLOWED_HOSTS)
    if not isinstance(payload, dict):
        raise ValueError("ERO reports index returned an unexpected payload")  # noqa: TRY004
    _reject_non_finite(payload)
    return payload


def _matches_report_organisation(row, query):
    ident = school_id(query)
    if ident:
        return str(row.get("moeNumberDisplay") or row.get("moeNumber") or "") == ident
    needle = query.strip().casefold()
    return needle in str(row.get("name") or "").casefold()


def _report_organisation_rows(payload):
    if not isinstance(payload, dict) or "reportOrganisation" not in payload:
        raise ValueError("ERO reports index returned an unexpected payload")
    _reject_non_finite(payload)
    rows = payload["reportOrganisation"]
    if not isinstance(rows, list):
        raise ValueError("ERO reports index returned an unexpected payload")  # noqa: TRY004
    return rows


def report_organisation_rows(payload, retrieved_at, query=None):
    rows = _report_organisation_rows(payload)
    results = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        if query is not None and not _matches_report_organisation(row, query):
            continue
        results.append(
            {
                "title": str(row.get("name") or "").strip(),
                "source_url": urljoin("https://www.ero.govt.nz", str(row.get("url") or "")),
                "retrieved_at": retrieved_at,
            }
        )
    return results


def resolve_report_organisation_url(payload, query):
    rows = _report_organisation_rows(payload)
    for row in rows:
        if isinstance(row, dict) and _matches_report_organisation(row, query):
            raw_url = str(row.get("url") or "").strip()
            if not raw_url:
                raise ValueError("ERO reports index returned an unexpected payload")
            resolved = urljoin("https://www.ero.govt.nz", raw_url)
            if urlparse(resolved).hostname not in ALLOWED_HOSTS:
                raise ValueError("ERO reports index returned an unexpected payload")
            return resolved
    raise ValueError("ERO institution ID was not present in the official reports index")


def resolve_institution_url(query, *, timeout=10, page_size=100):
    search_term = school_id(query) or query
    payload = fetch_reports_index(search_term, page_size=page_size, timeout=timeout)
    return resolve_report_organisation_url(payload, query)


def report_sections(page):
    sections = page["sections"]
    out = []
    current_school = None
    markers = []
    date_pattern = r"\b(\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{4})\b"
    for index, section in enumerate(sections):
        if section["level"] == 1:
            current_school = section["heading"]
        heading = section["heading"].casefold()
        end = next((cursor for cursor in range(index + 1, len(sections))
                    if sections[cursor]["level"] <= 2), len(sections))
        # The current site puts the signed date after the h3/h4 report body,
        # rather than immediately after the h2 school/month heading.
        text = PAGE_UPDATED.sub(" ", " ".join(f"{item['heading']} {item['text']}" for item in sections[index:end]))
        heading_has_date = re.search(date_pattern, section["heading"], re.IGNORECASE)
        text_has_date = re.search(date_pattern, text, re.IGNORECASE)
        is_report_marker = section["level"] == 2 and not LISTING_HEADING.search(heading) and (
            "report" in heading or any(key in heading for key in ("evaluation", "assurance", "profile")) or heading_has_date or text_has_date
        )
        if is_report_marker:
            current_date = None
            date_match = heading_has_date or text_has_date or re.search(date_pattern, text, re.IGNORECASE)
            if date_match:
                try:
                    current_date = datetime.strptime(date_match.group(1), "%d %b %Y").date().isoformat()  # noqa: DTZ007
                except ValueError:
                    try:
                        current_date = datetime.strptime(date_match.group(1), "%d %B %Y").date().isoformat()  # noqa: DTZ007
                    except ValueError:
                        pass
            markers.append((index, current_school, current_date))
    marker_indices = {item[0] for item in markers}
    for _, (index, school, published) in enumerate(markers):
        section = sections[index]
        end = len(sections)
        for cursor in range(index + 1, len(sections)):
            if (
                cursor in marker_indices
                or sections[cursor]["level"] < section["level"]
                or (section["level"] == 2 and sections[cursor]["level"] == 2)
            ):
                end = cursor
                break
        report_content = sections[index:end]
        slug = re.sub(r"[^a-z0-9]+", "-", section["heading"].casefold()).strip("-")
        institution = re.search(r"/institution/(\d+)", section["source_url"])
        stable_id = f"{institution.group(1) + '/' if institution else ''}{published or 'date-unknown'}:{slug}"
        out.append(
            {
                "id": stable_id,
                "school": school,
                "report_type": section["heading"],
                "published_on": published,
                "source_url": section["source_url"],
                "retrieved_at": section["retrieved_at"],
                "section": section,
                "sections": report_content,
            }
        )
    return sorted(out, key=lambda item: (item["published_on"] or "", item["id"]), reverse=True)


def require_report(reports, requested):
    report = next((item for item in reports if item["id"] == requested), None)
    if report is None:
        raise ValueError("requested report ID was not found on the official institution page")
    return report
