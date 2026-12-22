"""Turn Parliament's select-committee feed records into the skill's own records.

Members of the public appear in this feed as submitters and petitioners. Their
names are removed here and are never returned.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import datetime
from zoneinfo import ZoneInfo

SITE = "https://selectcommittees.parliament.nz"
NZ = ZoneInfo("Pacific/Auckland")
GUID = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
NOT_SET_YEAR = 2090  # the feed writes 2099-01-01 when no closing date is set


def fold(value: object) -> str:
    text = unicodedata.normalize("NFKD", str(value or ""))
    return " ".join("".join(c for c in text if not unicodedata.combining(c)).casefold().split())


def parse_date(value: object) -> str | None:
    """Date part of a feed timestamp; the feed's 'not set' placeholders become None."""
    match = re.match(r"(\d{4})-\d{2}-\d{2}", value) if isinstance(value, str) else None
    return match.group(0) if match and 1800 < int(match.group(1)) < NOT_SET_YEAR else None


def parse_closing(value: object) -> tuple[str | None, str | None, str | None]:
    """closingDateNz is New Zealand wall-clock time, even though search rows add a 'Z'."""
    day = parse_date(value)
    if day is None:
        return None, None, None
    try:
        moment = datetime.fromisoformat(str(value)[:19])
    except ValueError as exc:
        raise ValueError(f"unreadable closing date {value!r}") from exc
    if len(str(value)) < 16 or (moment.hour, moment.minute) == (0, 0):
        return day, None, None  # a bare date carries no closing time
    return day, moment.replace(tzinfo=NZ).isoformat(), "Pacific/Auckland"


def public_title(title: object) -> str:
    """Drop petitioners' names: 'Petition of NAME: SUBJECT' becomes 'Petition: SUBJECT'."""
    text = " ".join(str(title or "").split())
    if not text:
        raise ValueError("select-committee record has no title")
    match = re.match(r"^(.*?)\b([Pp]etitions?)((?: \d{4}/\d+)?) of (.+)$", text)
    if not match:
        return text
    before, word, number, rest = match.groups()
    subject = rest.split(": ", 1)[1] if ": " in rest else None
    if subject and re.match(r"^Petition \d{4}/\d+ of ", subject):
        subject = re.match(r"^Petition \d{4}/\d+", subject).group(0)
    return f"{before}{word}{number}: {subject}" if subject else f"{before}{word}{number} (petitioner's name left out)"


def committee_name(value: object) -> str | None:
    text = " ".join(str(value or "").split())
    return text if not text or text.casefold().endswith("committee") else f"{text} Committee"


def type_path(value: object) -> str:
    return re.sub(r"[^A-Za-z]", "", str(value or ""))


def has_closed(closing_date: str | None, closing_at: str | None) -> bool:
    now = datetime.now(NZ)
    return datetime.fromisoformat(closing_at) < now if closing_at else bool(closing_date) and closing_date < now.date().isoformat()


def normalise(row: dict, stamp: str, kind: str) -> dict[str, object]:
    """One search row. ``kind`` is submissions, business or reports."""
    feed_id = row.get("id")
    if not isinstance(feed_id, str) or not re.fullmatch(GUID, feed_id, re.I):
        raise ValueError("select-committee record has no usable id")
    record_type = type_path(row.get("documentType"))
    closing_date, closing_at, timezone = parse_closing(row.get("closingDateNz"))
    if kind == "submissions" and "closingDateNz" not in row:
        raise ValueError("open submission has no closing-date field")
    # Business rows carry the day the feed listed them, often years after the event, so "date" stays empty.
    pages = {"submissions": f"make-a-submission/document/{feed_id}", "reports": f"v/6/{feed_id}"}
    attachment = row.get("attachmentId")
    return {
        "id": f"{record_type}/{feed_id}", "title": public_title(row.get("title")), "committee": committee_name(row.get("selectCommittee")) or None,
        "type": row.get("itemType") or row.get("documentType"), "parliament": row.get("parliamentNumber"),
        "date": {"submissions": closing_date, "reports": parse_date(row.get("publicationDate"))}.get(kind),
        "closing_date": closing_date, "closing_at": closing_at, "timezone": timezone,
        "closing_date_note": "no closing date has been set" if kind == "submissions" and closing_date is None else None,
        "status": ("closed" if has_closed(closing_date, closing_at) else "open") if kind == "submissions" else None,
        "document_url": f"{SITE}/download/SelectCommitteeReport/{attachment}" if kind == "reports" and attachment else None,
        "source_url": f"{SITE}/{pages.get(kind, f'v/0/{feed_id}')}", "retrieved_at": stamp,
    }


def plain_text(value: object) -> str | None:
    from html import unescape
    text = unescape(re.sub(r"<[^>]+>", " ", re.sub(r"</(?:p|li)>", "\n", str(value or ""))))
    return "\n".join(line for line in (" ".join(part.split()) for part in text.split("\n")) if line) or None


def normalise_call(detail: dict, stamp: str) -> dict[str, object]:
    row = {**detail, "documentType": "CallForSubmissions", "selectCommittee": detail.get("committeeName")}
    record = normalise(row, stamp, "submissions")
    expired = detail.get("isExpired")
    if not isinstance(expired, bool):
        raise ValueError("call for submissions does not say whether it has closed")
    body = detail.get("descriptionHtml") or {}
    return {
        **record, "status": "closed" if expired else record["status"], "opening_date": parse_date(detail.get("openingDateNz")),
        "description": plain_text(body.get("body")), "contact_email": detail.get("contactEmail") or None,
        "links": [{"title": link.get("displayName"), "url": link["uri"]} for link in detail.get("relatedLinks") or [] if str(link.get("uri", "")).startswith("https://")],
    }


def normalise_item(detail: dict, stamp: str) -> dict[str, object]:
    """Item detail. Reports use camelCase keys and other items PascalCase."""
    data = {key[:1].lower() + key[1:]: value for key, value in detail.items()}
    kind = "reports" if data.get("documentType") == "SelectCommitteeReport" else "business"
    row = {**data, "selectCommittee": data.get("reportedBy") or data.get("location"), "publicationDate": data.get("presentedDate") or data.get("documentDate")}
    closing_date, closing_at, timezone = parse_closing(data.get("publicSubmissionCalledDeadline"))
    reports = [{key[:1].lower() + key[1:]: value for key, value in item.items()} for item in data.get("reports") or []]
    return {
        **normalise(row, stamp, kind), "date": parse_date(row["publicationDate"]), "closing_date": closing_date, "closing_at": closing_at, "timezone": timezone,
        "status": data.get("status") or data.get("terminationType") or ("before committee" if data.get("beforeCommittee") else None),
        "submissions_called": data.get("publicSubmissionCalled"), "before_committee": data.get("beforeCommittee"),
        "reports": [
            {"title": public_title(item.get("title")), "presented_date": parse_date(item.get("presentedDate")),
             "document_url": f"{SITE}/download/SelectCommitteeReport/{item['attachmentId']}" if item.get("attachmentId") else None,
             "url": f"{SITE}/v/6/{item['id']}"}
            for item in reports
        ],
    }


def normalise_evidence(row: dict) -> dict[str, object]:
    feed_id = row.get("id")
    if not isinstance(feed_id, str) or not re.fullmatch(GUID, feed_id, re.I):
        raise ValueError("evidence record has no usable id")
    return {
        "id": feed_id, "title": "Submission or evidence (submitter's name left out)",
        "date_released": parse_date(row.get("dateReleased")), "url": f"{SITE}/committee-document/{feed_id}",
    }
