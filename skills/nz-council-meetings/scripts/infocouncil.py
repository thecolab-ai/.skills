"""Parsers for InfoCouncil public listing pages and agenda indexes.

Offline and strict: a page that does not match a known layout raises LayoutError,
so a redesign never looks like "no meetings".
"""
from __future__ import annotations

import html
import re
import unicodedata
from datetime import date, datetime, time
from typing import Any
from urllib.parse import parse_qs, urljoin, urlsplit
from zoneinfo import ZoneInfo

NZ = ZoneInfo("Pacific/Auckland")

GRID_CELLS = {
    "bpsGridDate": None,
    "bpsGridCommittee": None,
    "bpsGridAgenda": "agenda",
    "bpsGridAttachments": "agenda_attachments",
    "bpsGridMinutes": "minutes",
    "bpsGridMinutesAttachments": "minutes_attachments",
}
REQUIRED_CELLS = ("bpsGridDate", "bpsGridCommittee", "bpsGridAgenda", "bpsGridMinutes")
CARD_HEADINGS = (  # longest first: "Minutes Attachments" also starts with "Minutes"
    ("minutes attachments", "minutes_attachments"),
    ("minutes", "minutes"),
    ("agenda", "agenda"),
    ("attachments", "agenda_attachments"),
)

CLOCK = r"\d{1,2}(?:[.:]\d{2})?\s*[ap]\.?m\b\.?"
TIME_START = re.compile(rf"^({CLOCK})(?:\s*(?:-|–|to)\s*({CLOCK}))?", re.I)
RELATIVE_TIME = re.compile(
    r"^(?:(?:at|on|upon|after|following|immediately|directly|reconvened|reconvening)\b)[^()]{0,140}$", re.I
)
CANCELLED = re.compile(r"(?<!not )(?:\bmeeting\s+)?\bcancell?ed\b", re.I)
POSTPONED = re.compile(
    r"(?<!not )\bpostponed\b(?!\s+from)(?:\s+(?:to|until)\s+(?:[a-z]+day,?\s+)?\d{1,2}\s+[a-z]+(?:\s+\d{4})?)?", re.I
)


class LayoutError(ValueError):
    """The page no longer matches a layout this skill has been checked against."""


def text(fragment: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]*>", " ", fragment))).strip()


def fold(value: str) -> str:
    """Lower-case and drop macrons, so "Taupo" matches "Taupō"."""
    stripped = "".join(c for c in unicodedata.normalize("NFKD", value) if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", stripped).strip().casefold()


def attributes(tag: str) -> dict[str, str]:
    return {
        name.lower(): html.unescape(double or single)
        for name, double, single in re.findall(r"""([\w:$-]+)\s*=\s*(?:"([^"]*)"|'([^']*)')""", tag)
    }


# --- filter form -----------------------------------------------------------------

def _select(page: str, suffix: str) -> tuple[str, list[tuple[str, str, bool]]]:
    for match in re.finditer(r"(<select\b[^>]*>)(.*?)</select>", page, re.S | re.I):
        name = attributes(match[1]).get("name", "")
        if name.endswith(suffix):
            options = [
                (attributes(tag).get("value", ""), text(label), "selected" in tag.lower())
                for tag, label in re.findall(r"(<option\b[^>]*>)(.*?)</option>", match[2], re.S | re.I)
            ]
            if options:
                return name, options
    raise LayoutError(f"the listing page has no {suffix} filter")


def listed_years(page: str) -> tuple[int, list[int]]:
    """Return the year the page is showing and every year it offers."""
    _, options = _select(page, "ddlYear")
    try:
        years = [int(value) for value, _, _ in options]
        selected = [int(value) for value, _, chosen in options if chosen]
    except ValueError as exc:
        raise LayoutError("the year filter holds something other than years") from exc
    if len(selected) != 1:
        raise LayoutError("the page does not say which year it is showing")
    return selected[0], years


def listed_committees(page: str) -> list[str]:
    _, options = _select(page, "ddlCommittee")
    return [label for value, label, _ in options if value != "0" and label]


def year_form(page: str, year: int) -> dict[str, str]:
    """The fields the page's own View button submits for a whole year."""
    form: dict[str, str] = {}
    submit = None
    for tag in re.findall(r"<input\b[^>]*>", page, re.I):
        attrs = attributes(tag)
        if not attrs.get("name"):
            continue
        if attrs.get("type", "").lower() == "hidden":
            form[attrs["name"]] = attrs.get("value", "")
        elif attrs.get("type", "").lower() == "submit" and attrs["name"].endswith("btnView"):
            submit = (attrs["name"], attrs.get("value", ""))
    if submit is None or "__VIEWSTATE" not in form:
        raise LayoutError("the year filter form has changed")
    for suffix, value in (("ddlCommittee", "0"), ("ddlMonth", "0"), ("ddlYear", str(year))):
        form[_select(page, suffix)[0]] = value
    form[submit[0]] = submit[1]
    return form


# --- meeting rows ----------------------------------------------------------------

def _document(tag: str, label: str, kind: str, base_url: str) -> dict[str, Any]:
    attrs = attributes(tag)
    url = urljoin(base_url, attrs.get("href", ""))
    parts = urlsplit(url)
    if parts.path.lower().endswith("/redirecttodoc.aspx"):
        target = (parse_qs(parts.query).get("URL") or [""])[0]
        url = urljoin(base_url, target)
        parts = urlsplit(url)
    if parts.scheme != "https" or parts.hostname != urlsplit(base_url).hostname or not parts.path.lower().startswith("/open/"):
        raise LayoutError("a paper link points somewhere unexpected")
    title = text(attrs.get("title") or label)
    size = re.search(r"\(([\d.]+\s*[KMG]B)\)", title + " " + text(label), re.I)
    suffix = parts.path.rsplit(".", 1)[-1].lower()
    return {
        "type": kind,
        "format": "html" if suffix in ("htm", "html") else suffix,
        "title": title,
        "size": size[1] if size else None,
        "url": url,
    }


def _links(fragment: str, kind: str, base_url: str) -> list[dict[str, Any]]:
    return [
        _document(tag, label, kind, base_url)
        for tag, label in re.findall(r"(<a\b[^>]*\bhref=[^>]*>)(.*?)</a>", fragment, re.S | re.I)
    ]


def _date(value: str) -> date:
    for pattern in ("%d %b %Y", "%d %B %Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(value.strip(), pattern).date()
        except ValueError:
            continue
    raise LayoutError(f"unreadable meeting date {value[:40]!r}")


def _clock(value: str) -> time | None:
    match = re.match(r"(\d{1,2})(?:[.:](\d{2}))?\s*([ap])", value, re.I)
    if not match or not 1 <= int(match[1]) <= 12 or int(match[2] or 0) > 59:
        return None
    return time(int(match[1]) % 12 + (12 if match[3].lower() == "p" else 0), int(match[2] or 0))


def _meeting(date_text: str, time_text: str, title: str, location: str, documents: list[dict[str, Any]]) -> dict[str, Any]:
    if not title:
        raise LayoutError("a meeting has no name")
    day = _date(date_text)
    timing = TIME_START.match(time_text)
    clock = _clock(timing[1]) if timing else None
    at = datetime.combine(day, clock or time(12), NZ)
    offset = at.isoformat()[-6:]

    status = status_text = None
    for name, pattern in (("cancelled", CANCELLED), ("postponed", POSTPONED)):
        for source in (time_text, location, title):
            match = pattern.search(source)
            if match:
                status, status_text = name, match[0].strip()
                break
        if status:
            break

    # The time column is free text and sometimes names a licence or consent
    # applicant, so only the clock time or a "following the meeting" phrase is kept.
    if timing:
        shown, rest = timing[0].strip(), time_text[timing.end():].strip(" -–,.")
    elif RELATIVE_TIME.match(time_text):
        shown, rest = time_text, ""
    else:
        shown, rest = None, time_text
    if status_text:
        rest = rest.replace(status_text, "").strip(" -–,.")
        location = location.replace(status_text, "").strip(" -–,.")

    # Christchurch files reports released after a closed meeting in the same list.
    entry_type, released = "meeting", None
    if title.lower() == "released public excluded documents":
        entry_type, released, location = "released_document", location, ""
    elif re.search(r"\bsupplementary$", title, re.I):
        entry_type = "supplementary"

    return {
        "committee": title,
        "entry_type": entry_type,
        "released_document": released,
        "date": day.isoformat(),
        "start": at.isoformat() if clock else None,
        "utc_offset": offset,
        "time_text": shown,
        "time_note_withheld": bool(rest),
        "location": location or None,
        "status": status,
        "status_text": status_text,
        "documents": documents,
    }


def _grid_rows(page: str, base_url: str) -> list[dict[str, Any]]:
    rows = re.findall(r'<tr class="bpsGridMenu(?:Alt)?Item"[^>]*>(.*?)</tr>', page, re.S)
    if len(rows) != len(re.findall(r'class="bpsGridDate"', page)):
        raise LayoutError("some meeting rows could not be read")
    meetings = []
    for row in rows:
        cells = dict(re.findall(r'<td class="([^"]+)"[^>]*>(.*?)</td>', row, re.S))
        if any(name not in cells for name in REQUIRED_CELLS):
            raise LayoutError("a meeting row is missing a date, meeting, agenda or minutes column")
        documents: list[dict[str, Any]] = []
        for name, fragment in cells.items():
            if name not in GRID_CELLS:
                raise LayoutError(f"the listing has a new column ({name[:40]})")
            kind = GRID_CELLS[name]
            if kind:
                documents += _links(fragment, kind, base_url)
        day, _, when = cells["bpsGridDate"].partition("<br")
        title, _, place = cells["bpsGridCommittee"].partition("<br")
        when, place = (value.partition(">")[2] for value in (when, place))
        meetings.append(_meeting(text(day), text(when), text(title), text(place), documents))
    return meetings


def _card_rows(page: str, base_url: str) -> list[dict[str, Any]]:
    rows = re.split(r'<div class="meeting-row"[^>]*>', page)[1:]
    if len(rows) != len(re.findall(r'class="meeting-date"', page)):
        raise LayoutError("some meeting rows could not be read")

    def field(row: str, name: str, required: bool = True) -> str:
        match = re.search(rf'<div class="{name}"[^>]*>(.*?)</div>', row, re.S)
        if not match and required:
            raise LayoutError(f"a meeting row has no {name}")
        return text(match[1]) if match else ""

    meetings = []
    for row in rows:
        documents: list[dict[str, Any]] = []
        for group in re.split(r'<div class="paper-group-header[^"]*"', row)[1:]:
            head, separator, items = group.partition('<div class="paper-items"')
            heading = text(head.partition(">")[2])
            kind = next((kind for start, kind in CARD_HEADINGS if heading.lower().startswith(start)), None)
            if not separator or not kind:
                raise LayoutError(f"the listing has a new group of papers ({heading[:40]})")
            documents += _links(items, kind, base_url)
        if len(documents) != len(re.findall(r'class="paper-link"', row)):
            raise LayoutError("some paper links could not be read")
        meetings.append(_meeting(
            field(row, "meeting-date"), field(row, "meeting-time"), field(row, "meeting-title"),
            field(row, "meeting-location", required=False), documents,
        ))
    return meetings


def parse_listing(page: str, base_url: str) -> dict[str, Any]:
    """Read one year's listing page in either the table or the card layout."""
    year, years = listed_years(page)
    if "Page$" in page:
        raise LayoutError("the listing is now split into pages, so it would be incomplete")
    if re.search(r'class="bps-search-results"', page):
        layout, meetings = "cards", _card_rows(page, base_url)
    elif re.search(r'id="pnlMenu"', page):
        layout, meetings = "table", _grid_rows(page, base_url)
    else:
        raise LayoutError("the meeting list was not found")
    if not meetings and re.search(r"RedirectToDoc\.aspx", page, re.I):
        raise LayoutError("the page links to papers but no meetings could be read")
    if any(not meeting["date"].startswith(str(year)) for meeting in meetings):
        raise LayoutError(f"the {year} list holds meetings from another year")
    livestream = None
    for tag in re.findall(r"<a\b[^>]*>", page):
        attrs = attributes(tag)
        if re.search(r"live.?stream", attrs.get("title", "") + attrs.get("href", ""), re.I) and attrs.get("href", "").startswith("https://"):
            livestream = attrs["href"]
            break
    return {
        "layout": layout,
        "year": year,
        "years": years,
        "committees": listed_committees(page),
        "livestream_page": livestream,
        "meetings": meetings,
    }


# --- agenda index ----------------------------------------------------------------

ITEM_ANCHOR = re.compile(r"^PDF(?:1_(?!Contents)|2_(?:ReportName|ProceedingOfCommittee)_)", re.I)


def agenda_index_url(document_url: str) -> str | None:
    """The HTML agenda is a frameset; its contents frame lists the item titles."""
    url, count = re.subn(r"_WEB\.html?$", "_BMK.htm", document_url, flags=re.I)
    return url if count else None


def parse_agenda_index(page: str, index_url: str) -> list[dict[str, str]]:
    """Return agenda item titles. Attachment titles are left out: they can name submitters."""
    if "bpsNavigationList" not in page:
        raise LayoutError("the agenda's contents list was not found")
    items = []
    for tag, label in re.findall(r"(<a\b[^>]*>)(.*?)</a>", page, re.S | re.I):
        attrs = attributes(tag)
        fragment = attrs.get("href", "").partition("#")[2]
        if "bpsNavigationListItem" not in attrs.get("class", "") or not ITEM_ANCHOR.match(fragment):
            continue
        # Word page headers can leak into a title, separated by control characters.
        title = text(label.split("\x07")[-1])
        if title:
            items.append({"title": title, "url": urljoin(index_url, attrs["href"])})
    if not items:
        raise LayoutError("the agenda's contents list has no item titles")
    return items
