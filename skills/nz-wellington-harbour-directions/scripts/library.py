"""Read Greater Wellington's document library search, which answers at most 100 documents at a time."""
from __future__ import annotations

import json
import re
from datetime import date, datetime
from urllib.parse import urlencode, urljoin, urlsplit

from common import InputError, SourceChanged, fetch
from empty_page import no_error

SITE = "https://www.gw.govt.nz"
SEARCH = SITE + "/document-library/search"
HOSTS = {"www.gw.govt.nz"}
CAP = 100


def day(value: str) -> str:
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        raise InputError(f"{value!r} is not a date; use YYYY-MM-DD") from None
    if not 1990 <= parsed.year <= 2100 or len(value) != 10:
        raise InputError(f"{value!r} is not a usable date")
    return value


def link(value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("missing document link")
    url = urljoin(SITE, value)
    if urlsplit(url).scheme != "https" or urlsplit(url).hostname != "www.gw.govt.nz":
        raise ValueError("link leaves the council site")
    return url


def document(item: dict) -> dict:
    title = " ".join(str(item["title"] or "").split())
    published = datetime.strptime(item["dateString"], "Published %d %b %Y").date().isoformat()
    if not title:
        raise ValueError("no title")
    size = re.fullmatch(r"\((\w+) ([\d.,]+ \w+)\)", str(item.get("fileMetaData") or "").strip())
    return {"title": title, "published": published, "page_url": link(item["url"]),
            "file_url": link(item["fileURL"]) if item.get("fileURL") else None,
            "file_type": size[1] if size else None, "file_size": size[2] if size else None,
            "summary": " ".join(str(item.get("summary") or "").split()) or None}


def request(filters: list[tuple[str, str]]) -> tuple[list[dict], int, int, str]:
    url = SEARCH + "?" + urlencode([*filters, ("sort", "desc")])
    try:
        data = no_error(json.loads(fetch(url, HOSTS, 4_000_000, expect_json=True)))
    except ValueError as exc:
        raise SourceChanged(str(exc)) from exc
    items = data.get("results") if isinstance(data, dict) else None
    count = data.get("meta", {}).get("count") if isinstance(data, dict) and isinstance(data.get("meta"), dict) else None
    if not isinstance(items, list) or type(count) is not int or count < len(items) or (count > 0) != bool(items):
        raise SourceChanged("the document search no longer gives results with a matching count")
    good, skipped = [], 0
    for item in items:
        try:
            good.append(document(item))
        except (KeyError, TypeError, ValueError):
            skipped += 1
    if items and not good:
        raise SourceChanged("no document in the search answer could be read")
    if len(items) < min(count, CAP):
        raise SourceChanged(f"the search says {count} documents but sent only {len(items)}")
    return good, skipped, count, url


def read(filters: list[tuple[str, str]], since: str | None, until: str | None, want: int, keep=lambda row: True,
         requests: int = 8) -> tuple[list[dict], dict]:
    """Newest first. Asks again from the oldest date seen until enough documents match or none are left."""
    if since and until and since > until:
        raise InputError("--from is after --to")
    rows: dict[str, dict] = {}
    skipped, first_url, total, upper, finished = 0, None, None, until, False
    for _ in range(requests):
        window = [(k, v) for k, v in (("dateFrom", since), ("dateTo", upper)) if v]
        found, bad, count, url = request([*filters, *window])
        first_url, total = first_url or url, count if total is None else total
        for row in found:
            if (since and row["published"] < since) or (upper and row["published"] > upper):
                raise SourceChanged("the search ignored the requested dates")
        before = len(rows)
        rows.update((row["page_url"], row) for row in found)
        skipped += bad
        if count <= CAP:
            finished = True
            break
        oldest = min(row["published"] for row in found)
        if sum(keep(r) for r in rows.values()) >= want or oldest == upper and len(rows) == before:
            break
        upper = oldest
    matched = sorted((r for r in rows.values() if keep(r)), key=lambda r: r["published"], reverse=True)
    oldest = min((r["published"] for r in rows.values()), default=None)
    meta = {"source_url": first_url, "documents_in_search": total, "documents_read": len(rows),
            "read_back_to": oldest if not finished else since, "skipped_count": skipped,
            "returned": min(len(matched), want), "matches_read": len(matched),
            "complete": finished and not skipped and len(rows) == total and len(matched) <= want}
    return matched[:want], meta
