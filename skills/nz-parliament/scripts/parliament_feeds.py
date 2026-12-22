"""Written questions, petitions and current-Parliament lookups for nz-parliament.

Every function takes ``request(url, payload=None)`` from ``cli.py`` so the network
layer and its error classes stay in one place.

The search feeds ignore a filter name they do not know and answer with every
record, so each filter used is probed with a value that cannot match
(``verify_filters``). A probe that still returns records stops the command.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime, timezone
from typing import Any, Callable
from zoneinfo import ZoneInfo

NZ = ZoneInfo("Pacific/Auckland")
CURRENT_PARLIAMENT_URL = "https://selectcommittees.parliament.nz/api/configuration/currentParliament"
QUESTIONS_BASE = "https://questions.parliament.nz"
QUESTIONS_SEARCH_URL = f"{QUESTIONS_BASE}/api/data/search"
QUESTIONS_FILTERS_URL = f"{QUESTIONS_BASE}/api/data/searchFilters"
PETITIONS_BASE = "https://petitions.parliament.nz"
PETITIONS_SEARCH_URL = f"{PETITIONS_BASE}/api/petition/search"
PETITION_URL = f"{PETITIONS_BASE}/api/petition"
GUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.I)
FIRST_PARLIAMENT = {"questions": 47, "petitions": 44}  # earliest with records, checked 2026-12-22
MAX_LIMIT = 50
REUSE_NOTE = "Reuse: CC BY 4.0, from an archived copy of Parliament's copyright page dated 28 October 2025. Check the live page before republishing."
SORT_SIGNATURES, SORT_DATE = 3, 2

Request = Callable[..., Any]


class ApiError(RuntimeError):
    """Classified CLI error with a stable repository exit code."""

    def __init__(self, message: str, *, code: int = 5, error_type: str = "upstream_error") -> None:
        super().__init__(message)
        self.code = code
        self.error_type = error_type


class InputError(ApiError):
    def __init__(self, message: str) -> None:
        super().__init__(message, code=2, error_type="invalid_input")


class BlockedError(ApiError):
    def __init__(self, message: str) -> None:
        super().__init__(message, code=4, error_type="blocked")


class SchemaError(ApiError):
    def __init__(self, message: str) -> None:
        super().__init__(message, code=6, error_type="schema_failure")


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def meta(source_url: str) -> dict[str, Any]:
    return {"source_url": source_url, "publisher": "New Zealand Parliament", "retrieved_at": utc_now()}


def fold(value: str) -> str:
    text = unicodedata.normalize("NFKD", value)
    return " ".join("".join(c for c in text if not unicodedata.combining(c)).casefold().split())


def words(value: str) -> list[str]:
    return re.findall(r"[^\W_]+", fold(value))


def nz_date(value: Any) -> str | None:
    return value[:10] if isinstance(value, str) and re.match(r"\d{4}-\d{2}-\d{2}", value) else None


def nz_time(value: Any) -> str | None:
    """The search feeds stamp New Zealand wall-clock times with a misleading 'Z'."""
    if not isinstance(value, str) or not value:
        return None
    try:
        return datetime.fromisoformat(value[:19]).replace(tzinfo=NZ).isoformat()
    except ValueError:
        return None


def current_parliament(request: Request) -> int:
    value = request(CURRENT_PARLIAMENT_URL)
    if isinstance(value, bool) or not isinstance(value, int) or not 55 <= value <= 200:
        raise SchemaError(f"unexpected current-Parliament response: {value!r}")
    return value


def check_page(limit: int, page: int) -> None:
    if not 1 <= limit <= MAX_LIMIT:
        raise InputError(f"--limit must be between 1 and {MAX_LIMIT}")
    if page < 1:
        raise InputError("--page must be >= 1")


def check_date(value: str | None, option: str) -> str | None:
    if value is None:
        return None
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise InputError(f"{option} must be a valid YYYY-MM-DD date") from exc
    if parsed.isoformat() != value:
        raise InputError(f"{option} must be a valid YYYY-MM-DD date")
    return value


def check_parliament(request: Request, number: int | None, feed: str) -> None:
    if number is None:
        return
    latest, first = current_parliament(request), FIRST_PARLIAMENT[feed]
    if not first <= number <= latest:
        raise InputError(f"--parliament must be between {first} and {latest} for {feed}")


def _search(request: Request, url: str, payload: dict[str, Any], rows_key: str, total_key: str) -> tuple[list[dict[str, Any]], int]:
    data = request(url, payload=payload)
    if not isinstance(data, dict):
        raise SchemaError(f"unexpected search response from {url}: expected a JSON object")
    rows, total = data.get(rows_key), data.get(total_key)
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise SchemaError(f"unexpected search response from {url}: {rows_key!r} is not a list of objects")
    if isinstance(total, bool) or not isinstance(total, int) or total < 0:
        raise SchemaError(f"unexpected search response from {url}: {total_key!r} is not a count")
    size, page = payload["pageSize"], payload["page"]
    expected = max(0, min(size, total - (page - 1) * size))
    if len(rows) != expected:
        raise SchemaError(f"search response from {url} is incomplete: {len(rows)} rows where {expected} were expected")
    return rows, total


_NOBODY = [{"id": "00000000-0000-0000-0000-000000000009", "name": "none"}]
IMPOSSIBLE: dict[str, Any] = {
    "keyword": "zqxjkvwpqz", "dateFrom": "2100-01-01", "dateTo": "1900-01-01",
    "parliament": 999, "status": "zqxjkvwpqz", "members": _NOBODY, "ministers": _NOBODY,
}


def verify_filters(request: Request, url: str, filters: dict[str, Any], rows_key: str, total_key: str) -> list[str]:
    """Prove the feed applies each filter: an impossible value must return nothing."""
    for name, value in filters.items():
        impossible = IMPOSSIBLE[name]
        if name == "parliament" and isinstance(value, str):
            impossible = str(impossible)
        _, total = _search(request, url, {name: impossible, "page": 1, "pageSize": 1}, rows_key, total_key)
        if total:
            raise SchemaError(
                f"the feed ignored the {name!r} filter ({total} records for an impossible value), so results would be wrong"
            )
    return sorted(filters)


def paging(total: int, returned: int, limit: int, page: int) -> dict[str, Any]:
    pages = -(-total // limit)
    if total and page > pages:
        raise InputError(f"--page {page} is past the last page ({pages})")
    return {"page": page, "page_size": limit, "pages": pages, "total": total, "count": returned, "complete": pages <= 1}


# ---------------------------------------------------------------------------
# Written questions
# ---------------------------------------------------------------------------

_HONORIFICS = {"rt", "hon", "dr", "sir", "dame"}


def resolve_people(filters: Any, group: str, query: str, parliament: int | None) -> list[dict[str, str]]:
    """Match a name to the feed's own list; more than one person is an error."""
    lists = filters.get(group) if isinstance(filters, dict) else None
    if not isinstance(lists, dict) or not lists:
        raise SchemaError(f"questions filter list has no {group!r}")
    wanted = set(words(query)) - _HONORIFICS
    option = "--minister" if group == "Ministers" else "--member"
    if not wanted:
        raise InputError(f"{option} needs a name")
    people: dict[str, dict[str, str]] = {}
    for number, entries in lists.items():
        if parliament is not None and str(number) != str(parliament):
            continue
        for entry in entries if isinstance(entries, list) else []:
            name, member_id = entry.get("DisplayName"), entry.get("MemberId")
            if not isinstance(name, str) or not isinstance(member_id, str):
                raise SchemaError(f"questions filter list has a malformed {group!r} entry")
            tokens = set(words(name)) - _HONORIFICS
            if wanted <= tokens:
                people.setdefault(" ".join(sorted(tokens)), {})[member_id] = name
    if not people:
        scope = f" in Parliament {parliament}" if parliament is not None else ""
        kind = "minister" if group == "Ministers" else "member"
        raise InputError(f"no {kind} matching {query!r}{scope} in the written-questions list; use a person's name, not a portfolio")
    exact = " ".join(sorted(wanted))
    if exact in people:
        people = {exact: people[exact]}
    if len(people) > 1:
        names = sorted({name for ids in people.values() for name in ids.values()})
        raise InputError(f"{query!r} matches {len(people)} people: {'; '.join(names[:15])}. Give the full name")
    return [{"id": member_id, "name": name} for member_id, name in next(iter(people.values())).items()]


def normalise_question(row: dict[str, Any]) -> dict[str, Any]:
    number, year, title = row.get("questionNumber"), row.get("questionYear"), row.get("title")
    released = nz_date(row.get("questionReleasedDate"))
    if not isinstance(number, int) or not isinstance(year, int) or not isinstance(title, str) or not released:
        raise SchemaError("unexpected written question: number, year, title or release date is missing")
    asker = re.match(r"^\d+ \(\d{4}\)\. (.+?) to the ", title)
    reply = (row.get("replyText") or "").strip() or None
    withdrawn = "question withdrawn" in title.casefold()
    return {
        "number": number, "year": year, "title": title,
        "asked_by": asker.group(1) if asker else None,
        "minister": row.get("ministerName") or None,
        "ministerial_role": row.get("ministerialDisplayName") or None,
        "status": "withdrawn" if withdrawn else "answered" if reply else "no reply in the feed",
        "question": (row.get("questionText") or "").strip() or None, "reply": reply,
        "released": released, "parliament": row.get("parliamentNumber"),
        "has_attachment": bool(row.get("attachmentId")), "last_modified": nz_time(row.get("lastModified")),
        "url": f"{QUESTIONS_BASE}/written-questions/question/{row['id']}" if row.get("id") else None,
    }


def _newest_question(request: Request) -> tuple[str | None, int]:
    rows, total = _search(request, QUESTIONS_SEARCH_URL, {"page": 1, "pageSize": 1}, "value", "@odata.count")
    if not rows:
        raise SchemaError("the written-questions feed returned no records at all")
    return normalise_question(rows[0])["released"], total


def search_questions(request: Request, *, query: str | None = None, minister: str | None = None, member: str | None = None,
                     date_from: str | None = None, date_to: str | None = None, parliament: int | None = None,
                     limit: int = 10, page: int = 1) -> dict[str, Any]:
    check_page(limit, page)
    check_date(date_from, "--from")
    check_date(date_to, "--to")
    if date_from and date_to and date_from > date_to:
        raise InputError("--from must not be after --to")
    if query is not None and not words(query):
        raise InputError("the search text must contain a word or number")
    check_parliament(request, parliament, "questions")
    filters: dict[str, Any] = {}
    if query is not None:
        filters["keyword"] = query.strip()
    if date_from:
        filters["dateFrom"] = date_from
    if date_to:
        filters["dateTo"] = date_to
    if parliament is not None:
        filters["parliament"] = parliament
    resolved = {}
    if minister or member:
        lists = request(QUESTIONS_FILTERS_URL)
        for name, group, key in ((minister, "Ministers", "ministers"), (member, "Members", "members")):
            if name:
                filters[key] = resolve_people(lists, group, name, parliament)
                resolved[key[:-1]] = sorted({person["name"] for person in filters[key]})
    verified = verify_filters(request, QUESTIONS_SEARCH_URL, filters, "value", "@odata.count")
    newest, feed_total = _newest_question(request)
    rows, total = _search(request, QUESTIONS_SEARCH_URL, {**filters, "page": page, "pageSize": limit}, "value", "@odata.count")
    results = [normalise_question(row) for row in rows]
    asker_ids = {person["id"].casefold() for person in filters.get("members", [])}
    for row, item in zip(rows, results):
        if (
            (parliament is not None and item["parliament"] != parliament)
            or (date_from and item["released"] < date_from)
            or (date_to and item["released"] > date_to)
            or (asker_ids and str(row.get("memberId")).casefold() not in asker_ids)
        ):
            raise SchemaError(f"the feed returned question {item['number']} ({item['year']}) outside the filters asked for")
    return {
        "meta": {**meta(QUESTIONS_SEARCH_URL), "latest_data": newest},
        "query": query, "matched_names": resolved, "filters_verified": verified, "feed_total": feed_total,
        **paging(total, len(results), limit, page), "results": results,
        "warnings": [f"Newest question in the feed was released {newest}.", REUSE_NOTE],
    }


def get_question(request: Request, number: int, year: int) -> dict[str, Any]:
    if number < 1 or not 2003 <= year <= datetime.now(NZ).year:
        raise InputError("give a question number of 1 or more and a year from 2003 to this year")
    label, size = f"{number} ({year})", 100
    for page in range(1, 11):
        rows, total = _search(request, QUESTIONS_SEARCH_URL, {"keyword": f'"{label}"', "page": page, "pageSize": size}, "value", "@odata.count")
        exact = [row for row in rows if row.get("questionNumber") == number and row.get("questionYear") == year]
        if len({row.get("id") for row in exact}) > 1:
            raise SchemaError(f"the feed holds more than one written question {label}")
        if exact:
            return {"meta": meta(QUESTIONS_SEARCH_URL), **normalise_question(exact[0]), "warnings": [REUSE_NOTE]}
        if page * size >= total:
            raise InputError(f"no written question {label} in the feed")
    raise SchemaError(f"written question {label} was not found in the first {size * 10} of {total} matches")


# ---------------------------------------------------------------------------
# Petitions. Petitioners are private people: their names are never returned and
# a search that only matches a petitioner's name returns nothing.
# ---------------------------------------------------------------------------

PETITION_STATUSES = {
    "open": "Open", "closed-for-signatures": "Closed For Signatures", "select-committee": "Select Committee",
    "referred-to-minister": "Referred To Minister", "reported": "Reported", "lapsed": "Lapsed",
}


def split_title(title: Any) -> tuple[str, str]:
    """Return (petitioner, subject) from 'Petition of NAME: SUBJECT'."""
    text = " ".join(title.split()) if isinstance(title, str) else ""
    match = re.match(r"^Petition of (.+?): (.+)$", text)
    if not match:
        raise SchemaError("a petition title no longer has the 'Petition of NAME: SUBJECT' form, so the petitioner's name cannot be removed")
    petitioner, subject = match.groups()
    numbered = re.match(r"^(Petition \d{4}/\d+) of .+$", subject)
    return petitioner, scrub(numbered.group(1) if numbered else subject, petitioner)


def scrub(text: Any, petitioner: str) -> str | None:
    if not isinstance(text, str) or not text.strip():
        return None
    return re.sub(re.escape(petitioner), "[petitioner]", text.strip(), flags=re.I)


def normalise_petition(row: dict[str, Any], *, today: date | None = None) -> dict[str, Any]:
    _, subject = split_title(row.get("title"))
    petition_id, status, signatures = row.get("id"), row.get("status"), row.get("signatureCount")
    if not isinstance(petition_id, str) or not GUID_RE.match(petition_id) or not isinstance(status, str):
        raise SchemaError("unexpected petition: id or status is missing")
    if isinstance(signatures, bool) or not isinstance(signatures, int):
        raise SchemaError("unexpected petition: signature count is missing")
    closes, now = nz_date(row.get("iobClosingDate")), (today or datetime.now(NZ).date()).isoformat()
    still_open: bool | None = False
    if status == "Open":
        # The feed keeps the label "Open" after signing ends, so use the closing date.
        still_open = None if closes is None or closes == now else closes > now
        if still_open is False:
            status = PETITION_STATUSES["closed-for-signatures"]
    return {
        "id": petition_id, "subject": subject, "status": status, "status_as_published": row["status"],
        "open_for_signatures": still_open, "signatures": signatures,
        "closing_date": closes, "last_modified": nz_time(row.get("lastModified")),
        "url": f"{PETITIONS_BASE}/{petition_id}",
    }


def _matches_only_petitioner(request: Request, row: dict[str, Any], query: str) -> bool:
    """True when a search word is in the petitioner's name but not in the petition itself."""
    petitioner, subject = split_title(row.get("title"))
    suspects = (set(words(query)) & set(words(petitioner))) - set(words(subject))
    if not suspects:
        return False
    detail = request(f"{PETITION_URL}/{row.get('id')}")
    if not isinstance(detail, dict):
        raise SchemaError("unexpected petition detail response: expected a JSON object")
    text = " ".join(scrub(detail.get(key), petitioner) or "" for key in ("request", "reason"))
    return bool(suspects - set(words(text)))


def search_petitions(request: Request, *, query: str | None = None, status: str | None = None, parliament: int | None = None,
                     sort: str = "date", limit: int = 20, page: int = 1) -> dict[str, Any]:
    check_page(limit, page)
    if query is not None and not words(query):
        raise InputError("the search text must contain a word or number")
    check_parliament(request, parliament, "petitions")
    filters: dict[str, Any] = {}
    if query is not None:
        filters["keyword"] = query.strip()
    if status is not None:
        filters["status"] = PETITION_STATUSES[status]
    if parliament is not None:
        filters["parliament"] = str(parliament)
    verified = verify_filters(request, PETITIONS_SEARCH_URL, filters, "results", "totalResults")
    payload = {**filters, "column": SORT_SIGNATURES if sort == "signatures" else SORT_DATE, "direction": 1, "page": page, "pageSize": limit}
    rows, total = _search(request, PETITIONS_SEARCH_URL, payload, "results", "totalResults")
    if not rows and not filters:
        raise SchemaError("the petitions feed returned no records at all")
    counts = [row.get("signatureCount") for row in rows]
    if sort == "signatures" and all(isinstance(n, int) for n in counts) and counts != sorted(counts, reverse=True):
        raise SchemaError("the feed no longer sorts petitions by signatures")
    kept = [row for row in rows if query is None or not _matches_only_petitioner(request, row, query)]
    results = [normalise_petition(row) for row in kept]
    wanted = filters.get("status")
    # On its closing day a petition can be under either label, so open_for_signatures is None then.
    if wanted and any(wanted not in {item["status"], item["status_as_published"]} and item["open_for_signatures"] is not None for item in results):
        raise SchemaError(f"the feed returned petitions that are not {wanted!r}")
    warnings = ["Petitioners' names are left out; there is no search by petitioner.", REUSE_NOTE]
    pages = paging(total, len(results), limit, page)
    if query is not None:
        # Do not report how many were left out: that would confirm a petitioner's name.
        warnings.insert(0, "Petitions that match only a petitioner's name are left out.")
        if pages["complete"]:
            pages["total"] = len(results)
        else:
            warnings.insert(1, "The total can include petitions that were left out.")
    return {
        "meta": meta(PETITIONS_SEARCH_URL), "query": query, "status": status, "parliament": parliament, "sort": sort,
        "filters_verified": verified, **pages, "results": results, "warnings": warnings,
    }


def get_petition(request: Request, petition_id: str) -> dict[str, Any]:
    cleaned = petition_id.strip()
    if not GUID_RE.match(cleaned):
        raise InputError("give the petition id from 'petitions' (a GUID)")
    url = f"{PETITION_URL}/{cleaned}"
    try:
        detail = request(url)
    except ApiError as exc:
        if "HTTP 404" in str(exc):
            raise InputError(f"no petition with id {cleaned}") from exc
        raise
    if not isinstance(detail, dict) or not isinstance(detail.get("status"), dict):
        raise SchemaError("unexpected petition detail response: expected an object with a status")
    if str(detail.get("id")).casefold() != cleaned.casefold():
        raise SchemaError("the feed returned a different petition from the one asked for")
    petitioner, subject = split_title(detail.get("title"))
    published, closed = detail["status"].get("statusName"), detail.get("isClosed")
    signatures = detail.get("signatureCount")
    if not isinstance(published, str) or isinstance(signatures, bool) or not isinstance(signatures, int):
        raise SchemaError("unexpected petition detail: status name or signature count is missing")
    open_now = published == "Open" and closed is False
    minister_url, government_url = detail.get("responseFromMinisterUrl"), detail.get("responseFromGovernmentUrl")
    return {
        "meta": meta(url), "id": cleaned, "subject": subject,
        "request": scrub(detail.get("request"), petitioner),
        "status": PETITION_STATUSES["closed-for-signatures"] if published == "Open" and closed is True else published,
        "status_as_published": published, "status_date": nz_date(detail["status"].get("statusDate")),
        "status_history": [
            {"status": item.get("statusName"), "date": nz_date(item.get("statusDate"))}
            for item in detail.get("statuses") or [] if isinstance(item, dict)
        ],
        "open_for_signatures": open_now if isinstance(closed, bool) else None,
        "signatures": signatures,
        "closing_date": nz_date(detail.get("signatureClosingDate")),
        "petition_date": nz_date(detail.get("petitionDate")), "parliament": detail.get("parliamentNumber"),
        "presented_date": nz_date(detail.get("presentedDate")), "select_committee": detail.get("selectCommittee") or None,
        "referred_date": nz_date(detail.get("dateReferred")), "lapsed_date": nz_date(detail.get("lapsedDate")),
        "response_due": nz_date(detail.get("responseDueDate")),
        "minister_response_url": _absolute(minister_url), "government_response_url": _absolute(government_url),
        "reports": [
            {"status": item.get("status"), "presented_date": nz_date(item.get("presentedDate")),
             "url": f"https://selectcommittees.parliament.nz/v/SelectCommitteeReport/{item['id']}"}
            for item in detail.get("reports") or [] if isinstance(item, dict) and item.get("id")
        ],
        "url": f"{PETITIONS_BASE}/{cleaned}",
        "warnings": ["The petitioner's name and written reasons are left out; read them on the linked page.", REUSE_NOTE],
    }


def _absolute(path: Any) -> str | None:
    if not isinstance(path, str) or not path.strip():
        return None
    return path if path.startswith("https://") else f"{PETITIONS_BASE}/{path.lstrip('/')}"
