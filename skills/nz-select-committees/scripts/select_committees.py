"""Parse official New Zealand Parliament select-committee pages."""
from __future__ import annotations

import re
from datetime import datetime
from html import unescape
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse
from zoneinfo import ZoneInfo

HOSTS = {"www.parliament.nz", "www3.parliament.nz"}


class AccessChallengeError(RuntimeError):
    """Raised when Parliament returns an anti-bot or CAPTCHA challenge page."""


def _listing_kind(source_path: str) -> str:
    if "/make-a-submission/" in source_path:
        return "submissions"
    if "/business-before-committees" in source_path:
        return "business"
    if "/evidence-submissions" in source_path:
        return "evidence"
    if "/reports/" in source_path:
        return "reports"
    if source_path.rstrip("/").endswith("/scl"):
        return "committees"
    return "unknown"


def _is_record_path(kind: str, path: str) -> bool:
    path = path.rstrip("/")
    prefixes = {
        "submissions": ("/en/pb/sc/make-a-submission/document/",),
        "business": ("/en/pb/sc/business-before-committees/",),
        "evidence": ("/en/pb/sc/evidence-submissions/", "/en/pb/sc/submissions-and-advice/"),
        "reports": ("/en/pb/sc/reports/",),
        "committees": ("/en/pb/sc/scl/",),
    }.get(kind, ())
    return any(path.startswith(prefix) and len(path) > len(prefix.rstrip("/")) for prefix in prefixes)


def clean(value: str) -> str:
    value = re.sub(r"<!--.*?-->", " ", value, flags=re.S)
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", value)).replace("\xa0", " ").split())


def parse_deadline(text: str) -> tuple[str | None, str | None, str | None]:
    closing = re.search(r"(?:close|closing)[^\d]{0,80}(\d{1,2}\s+[A-Za-z]+\s+\d{4}(?:\s+(?:at\s+)?\d{1,2}(?:[.:]\d{2})?\s*(?:am|pm))?)", text, re.I)
    candidate = closing.group(1) if closing else text
    match = re.search(r"(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})(?:\s+(?:at\s+)?(\d{1,2})(?:[.:](\d{2}))?\s*(am|pm))?", candidate, re.I)
    if not match:
        return None, None, None
    try:
        day = datetime.strptime(" ".join(match.group(i) for i in (1, 2, 3)), "%d %B %Y")
    except ValueError:
        return None, None, None
    date_value = day.date().isoformat()
    if not match.group(4):
        return date_value, None, None
    raw_hour = int(match.group(4))
    minute = int(match.group(5) or 0)
    if not (1 <= raw_hour <= 12 and 0 <= minute <= 59):
        return date_value, None, None
    hour = raw_hour % 12 + (12 if match.group(6).casefold() == "pm" else 0)
    local = day.replace(hour=hour, minute=minute, tzinfo=ZoneInfo("Pacific/Auckland"))
    return date_value, local.isoformat(), "Pacific/Auckland"


def parse_listing(html: str, source_url: str, retrieved_at: str) -> list[dict[str, object]]:
    if re.search(r"radware|captcha page|hcaptcha|awswaf", html, re.I):
        raise AccessChallengeError("Parliament source returned an access challenge")
    host = urlparse(source_url).hostname
    kind = _listing_kind(urlparse(source_url).path)
    if kind == "unknown":
        raise ValueError("Parliament listing URL was not a supported select-committee route")
    rows: list[dict[str, object]] = []
    blocks = re.findall(r"<(tr|li|article)\b[^>]*>(.*?)</\1>", html, re.I | re.S)
    for _, block in blocks:
        link = re.search(r'<a\b[^>]*href="([^"]+)"[^>]*>(.*?)</a>', block, re.I | re.S)
        if not link: continue
        url = urljoin(source_url, unescape(link.group(1)))
        if urlparse(url).hostname not in HOSTS | {host}: continue
        if not _is_record_path(kind, urlparse(url).path): continue
        title, context = clean(link.group(2)), clean(block)
        if not title or title.casefold() in {"rss", "next", "previous", "view all"}: continue
        cells = [clean(value) for value in re.findall(r"<td\b[^>]*>(.*?)</td>", block, re.I | re.S)]
        closing_date, closing_at, timezone = parse_deadline(context)
        # Between Parliaments (e.g. after the 1 October 2026 dissolution) open items publish "N/A"
        # in the closing-date cell; keep them as open items with no deadline rather than dropping them.
        no_deadline = bool(cells) and cells[-1].casefold() == "n/a"
        if kind == "submissions" and (len(cells) < 2 or not (closing_date or no_deadline) or "submission" not in context.casefold()):
            continue
        if kind == "reports" and not closing_date:
            continue
        rows.append({
            "id": urlparse(url).path.rstrip("/").split("/")[-1], "title": title,
            "committee": cells[1] if len(cells) > 2 else None,
            "date": closing_date, "closing_date": closing_date, "closing_at": closing_at, "timezone": timezone,
            "status": "open" if "submissions are now being invited" in context.casefold() else None,
            "context": context[:1200], "source_url": url, "retrieved_at": retrieved_at,
        })
    dedup = {str(row["source_url"]): row for row in rows}
    if not dedup and not re.search(r"No items were found|Displaying 0", html, re.I):
        raise ValueError("Parliament listing contained no recognisable records")
    return list(dedup.values())


_HEADINGS = {"h1", "h2", "h3", "h4", "h5", "h6"}
_LISTS = {"ul", "ol"}
_ROLE = r"(?P<role>Deputy Chairperson|Chairperson|Member)"
# Roster entries name the role after the member ("X — Chairperson", "X, Chairperson",
# "X Chairperson"), in brackets ("X (Chairperson)") or before them ("Chairperson: X").
_ROSTER_ROLES = (
    re.compile(rf"(?P<name>.+?)\s*[(\[]\s*{_ROLE}\s*[)\]]", re.I),
    re.compile(rf"(?P<name>.+?)(?:\s*[-–—,:]\s*|\s+){_ROLE}", re.I),
    re.compile(rf"{_ROLE}\s*[-–—:]\s*(?P<name>.+)", re.I),
)


def _roster_role(item: str) -> tuple[str, str] | None:
    """Return (name, role) when a roster entry states the member's role."""
    for pattern in _ROSTER_ROLES:
        match = pattern.fullmatch(item)
        if match and match.group("name").strip(" ,:-–—"):
            return match.group("name").strip(" ,:-–—"), match.group("role").title()
    return None


def _is_membership_heading(text: str, page_title: str) -> bool:
    if re.search(r"\b(?:eligibility|criteria|requirements)\b", text, re.I):
        return False
    return bool(re.fullmatch(
        r"(?:(?:Current )?(?:Select )?(?:Committee )?)?(?:Members|Membership)"
        r"|Members of (?:the )?(?:.* )?Committee"
        r"|.+ Committee membership", text, re.I,
    )) or text.casefold() == f"{page_title.casefold()} membership"


# A short label such as "Former members" introduces a list of people who have left the
# committee; it (and following lists until a new label or heading) is never the roster.
# The whole label must be the heading: a sentence that merely mentions former members
# ("... and excludes former members.") does not mark the list as former.
_FORMER_LABEL = re.compile(
    r"(?:former|past|previous|outgoing|retired|earlier)\s+(?:[\w-]+\s+){0,2}?members?(?:hip)?"
    r"(?:\s+of\s+(?:the\s+)?(?:[\w-]+\s+){0,4}?committee)?", re.I)
_LABEL_QUALIFIER = re.compile(r"\s*(?:\([^()]*\d{4}[^()]*\)|,?\s*(?:since\s+)?\d{4}(?:\s*[-–—]\s*(?:\d{4}|present))?)$", re.I)
_OFFICER_ROLES = {"Chairperson", "Deputy Chairperson"}
_NAME_PARTICLES = {"te", "o", "a", "ki", "van", "von", "de", "der", "den", "du", "da", "di", "le", "la", "mc", "and"}
_NAME_WORD = re.compile(r"[^\W\d_][^\W\d_'’.-]*(?:['’.-][^\W\d_]*)*\.?")


def _looks_like_name(item: str) -> bool:
    """True for a bare roster entry such as "Tane Example (Te Tai Tokerau)" or "Hon Jane Doe MP".

    Blurb or link lists ("Members are appointed by the House", "Download biographies")
    contain lower-case prose words and are rejected.
    """
    base = re.sub(r"\s*[(\[][^)\]]*[)\]]", " ", item)
    base = re.sub(r"\s*,\s*", " ", base)
    words = base.split()
    if not 2 <= len(words) <= 7:
        return False
    for word in words:
        if not _NAME_WORD.fullmatch(word):
            return False
        if word[0].islower() and word.casefold() not in _NAME_PARTICLES:
            return False
    return True


class RosterParser(HTMLParser):
    _excluded = {"nav", "header", "footer", "script", "style", "template"}

    def __init__(self, page_title: str) -> None:
        super().__init__()
        self.page_title = page_title
        self.excluded: list[str] = []
        self.heading: list[str] | None = None
        self.in_membership = False
        self.section = 0
        self.former = False
        self.label: list[str] = []
        self.depth = 0
        self.item: list[str] | None = None
        self.items: list[str] = []
        self.candidates: list[dict[str, object]] = []

    def handle_starttag(self, tag: str, _attrs: list[tuple[str, str | None]]) -> None:
        if tag in self._excluded:
            self.excluded.append(tag)
        if self.excluded:
            return
        if tag in _HEADINGS and not self.depth:
            self.heading = []
            self.in_membership = False
            self.former = False
            self.label = []
            self.section += 1
        elif tag in _LISTS and self.in_membership:
            if not self.depth:
                # The clause just before a list labels it; a new label replaces the old
                # state ("Current members:" after a former list restores eligibility).
                clauses = [c for c in re.split(r"[.!?]+", " ".join("".join(self.label).split())) if c.strip()]
                if clauses:
                    label = clauses[-1].strip().rstrip(":").strip()
                    # Drop a trailing date qualifier: "Former members (2020–2023)".
                    label = _LABEL_QUALIFIER.sub("", label).rstrip(":").strip()
                    self.former = bool(_FORMER_LABEL.fullmatch(label))
            self.depth += 1
        elif tag == "li" and self.depth == 1:
            self._finish_item()
            self.item = []
        elif tag == "br" and self.item is not None and self.depth == 1:
            self.item.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if self.excluded:
            if tag == self.excluded[-1]:
                self.excluded.pop()
            return
        if tag in _HEADINGS and self.heading is not None:
            text = " ".join("".join(self.heading).split()).rstrip(":").strip()
            self.in_membership = _is_membership_heading(text, self.page_title)
            self.heading = None
        elif tag == "li" and self.depth == 1:
            self._finish_item()
        elif tag in _LISTS and self.depth:
            if self.depth == 1:
                self._finish_item()
                if self.items:
                    self.candidates.append({"items": self.items, "section": self.section, "former": self.former})
                    self.items = []
                self.label = []
            self.depth -= 1

    def handle_data(self, data: str) -> None:
        if self.excluded:
            return
        if self.heading is not None:
            self.heading.append(data)
        elif self.in_membership and not self.depth:
            self.label.append(data)
        if self.item is not None and self.depth == 1:
            self.item.append(data)

    def _finish_item(self) -> None:
        if self.item is not None:
            text = " ".join("".join(self.item).split())
            if text:
                self.items.append(text)
            self.item = None


def _role_share(items: list[str]) -> float:
    return sum(_roster_role(item) is not None for item in items) / len(items)


def _parse_membership(html: str, title: str) -> list[dict[str, str]]:
    parser = RosterParser(title)
    parser.feed(html)
    parser.close()
    current = [c for c in parser.candidates if not c["former"]]
    if not current:
        return []
    best = max(current, key=lambda c: _role_share(c["items"]))
    roster = list(best["items"])
    roles = [_roster_role(item) for item in roster]
    if roles and all(role and role[1] in _OFFICER_ROLES for role in roles):
        # An officers-only list (chair and deputy) is often followed or preceded by the
        # ordinary members in a separate list under the same heading: take adjacent
        # same-section lists whose every entry is a name or a stated role.
        index = parser.candidates.index(best)
        def joins(candidate: dict[str, object]) -> bool:
            return (candidate["section"] == best["section"] and not candidate["former"]
                    and all(_roster_role(i) is not None or _looks_like_name(i) for i in candidate["items"]))
        before = index - 1
        while before >= 0 and joins(parser.candidates[before]):
            roster = list(parser.candidates[before]["items"]) + roster
            before -= 1
        after = index + 1
        while after < len(parser.candidates) and joins(parser.candidates[after]):
            roster += list(parser.candidates[after]["items"])
            after += 1
    members = []
    for item in roster:
        name, role = _roster_role(item) or (item, "Member")
        members.append({"name": name, "role": role})
    return members


def parse_detail(html: str, source_url: str, retrieved_at: str) -> dict[str, object]:
    if re.search(r"radware|captcha page|hcaptcha|awswaf", html, re.I):
        raise AccessChallengeError("Parliament source returned an access challenge")
    heading = re.search(r"<h1\b[^>]*>(.*?)</h1>", html, re.I | re.S) or re.search(r"<h2\b[^>]*>(.*?)</h2>", html, re.I | re.S)
    if not heading:
        raise ValueError("Parliament detail page contained no item title")
    plain = clean(html)
    closing_date, closing_at, timezone = parse_deadline(plain)
    title = clean(heading.group(1))
    membership = _parse_membership(html, title)
    evidence: list[dict[str, str]] = []
    for href, label in re.findall(r'<a\b[^>]*href="([^"]+)"[^>]*>(.*?)</a>', html, re.I | re.S):
        url = urljoin(source_url, unescape(href))
        link_title = clean(label)
        if urlparse(url).hostname not in HOSTS or not link_title:
            continue
        if re.search(r"evidence|submission|transcript|briefing", f"{link_title} {url}", re.I) or urlparse(url).path.lower().endswith((".pdf", ".doc", ".docx")):
            evidence.append({"title": link_title, "url": url})
    return {
        "id": urlparse(source_url).path.rstrip("/").split("/")[-1], "title": title,
        "closing_date": closing_date, "closing_at": closing_at, "timezone": timezone,
        "membership": membership, "evidence": list({item["url"]: item for item in evidence}.values()),
        "source_url": source_url, "retrieved_at": retrieved_at,
    }
