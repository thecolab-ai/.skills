#!/usr/bin/env python3
"""Track official select committees, open submissions, business, evidence and reports."""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "lib"))
import nzfetch  # noqa: E402
from result_contract import result_envelope, utc_now  # noqa: E402
from select_committees import (  # noqa: E402
    GUID, NZ, SITE, committee_name, fold, normalise, normalise_call, normalise_evidence, normalise_item,
)

ALLOWED = {"selectcommittees.parliament.nz"}
SEARCH = f"{SITE}/api/Data/search"
CURRENT = f"{SITE}/api/Configuration/currentParliament"
COMMITTEES = f"{SITE}/api/SelectCommitteeServices/selectcommittees"
CALL = f"{SITE}/api/SelectCommitteeServices/callforsubmissions"
FILTERS = f"{SITE}/api/Content/filters"
PRESETS = {"reports": 0, "business": 1, "submissions": 3, "evidence": 4}
FIRST_PARLIAMENT = 43
FEED_PAGE = 1000  # the most rows one request returns
WARNINGS = [
    "This connector never submits on a user's behalf.",
    "Verify the exact closing time on the linked official item. Times are New Zealand time.",
    "Reuse terms are unconfirmed: Parliament's copyright page could not be read.",
]
# Values no record can match. The feed can ignore a filter without an error, so
# each one used must return nothing for its impossible value.
IMPOSSIBLE = {"keyword": "zqxjkvwpqz", "dateFrom": "2100-01-01", "parliament": "999", "selectCommittee": "00000000-0000-0000-0000-000000000009"}


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(description=__doc__); commands = root.add_subparsers(dest="command", required=True)

    def add(name: str, help_text: str, *, paged: bool = False) -> argparse.ArgumentParser:
        child = commands.add_parser(name, help=help_text)
        child.add_argument("--limit", type=int, default=50); child.add_argument("--json", action="store_true")
        if paged:
            child.add_argument("--page", type=int, default=1); child.add_argument("--parliament", type=int, help="Parliament number (43 or later); business defaults to the newest with records")
        return child

    add("committees", "current committees"); add("open-submissions", "calls for submissions that are open now")
    add("closing-soon", "open calls with a closing date in the next N days").add_argument("--days", type=int, required=True)
    add("business", "items before a committee, or handled by it", paged=True).add_argument("--committee", required=True)
    add("evidence", "released submissions and evidence on one item").add_argument("item_id", help="an id from another command, or the item's exact title")
    add("reports", "committee reports presented since a date", paged=True).add_argument("--since", required=True)
    add("item", "one item's detail, or items whose title contains the text").add_argument("id")
    return root


def _fetch(url: str, payload: dict | None = None):
    headers = {"Accept": "application/json", "Origin": SITE, "Referer": f"{SITE}/"}
    if payload is not None:
        headers["Content-Type"] = "application/json"
    try:
        body = nzfetch.fetch_text(url, timeout=45, allowed_hosts=ALLOWED, headers=headers, expect_json=True, method="GET" if payload is None else "POST", data=None if payload is None else json.dumps(payload).encode())
    except nzfetch.FetchError as exc:
        if not isinstance(exc, nzfetch.Blocked) and re.search(r"perfdrive\.com|radware", str(exc), re.I):
            raise nzfetch.Blocked(f"Parliament redirected to a bot challenge: {exc}") from exc
        raise
    try:
        return json.loads(body)
    except json.JSONDecodeError as exc:
        if re.search(r"radware|captcha|awswaf", body, re.I):
            raise nzfetch.Blocked("Parliament returned an access challenge") from exc
        raise ValueError(f"the select-committee feed did not return JSON from {url}") from exc


def _rows(kind: str, filters: dict, page: int, size: int) -> tuple[list[dict], int]:
    # Without a sort column the feed fails on open calls and evidence.
    sort = {"column": 0, "direction": 1} if kind in {"submissions", "evidence"} else {}
    data = _fetch(SEARCH, {"documentPreset": PRESETS[kind], **sort, **filters, "page": page, "pageSize": size})
    rows, total = (data.get("results"), data.get("totalResults")) if isinstance(data, dict) else (None, None)
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows) or not isinstance(total, int) or isinstance(total, bool):
        raise ValueError("the select-committee search response lacked its records or count")
    expected = max(0, min(size, total - (page - 1) * size))
    if len(rows) != expected:
        raise ValueError(f"the select-committee search response is incomplete: {len(rows)} records where {expected} were expected")
    return rows, total


def search(kind: str, filters: dict, page: int, size: int) -> tuple[list[dict], int]:
    for name in filters:
        if _rows(kind, {name: IMPOSSIBLE[name]}, 1, 1)[1]:
            raise ValueError(f"the select-committee feed ignored the {name!r} filter, so results would be wrong")
    rows, total = _rows(kind, filters, page, size)
    if total and not rows:
        raise LookupError(f"--page {page} is past the last page")
    if "parliament" in filters and any(str(row.get("parliamentNumber")) != filters["parliament"] for row in rows):
        raise ValueError("the select-committee feed returned a record from another Parliament")
    return rows, total


def current_parliament() -> int:
    value = _fetch(CURRENT)
    if isinstance(value, bool) or not isinstance(value, int) or not 55 <= value <= 200:
        raise ValueError(f"unexpected current-Parliament response: {value!r}")
    return value


def parse_input_date(value: str, option: str) -> date:
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise LookupError(f"{option} must be a valid YYYY-MM-DD date") from exc
    if parsed.isoformat() != value:
        raise LookupError(f"{option} must be a valid YYYY-MM-DD date")
    return parsed


def resolve_committee(query: str, parliament: int | None) -> tuple[str, str]:
    """Match a committee name to one id in the feed's own list."""
    data = _fetch(FILTERS)
    ranges = ((data.get("indexLookupsBusiness") or {}).get("parliamentCommitteeRanges") if isinstance(data, dict) else None)
    if not isinstance(ranges, dict) or not ranges:
        raise ValueError("the select-committee feed listed no committees to filter by")
    found: dict[str, str] = {}
    for number in sorted((key for key in ranges if key), key=int):
        if parliament is None or int(number) == parliament:
            found.update({entry["id"]: entry["name"] for entry in ranges[number] if entry["name"] != "Unknown Committee"})
    if parliament is None or not found:  # a new Parliament may not be in the filter list yet
        found.update({entry["id"]: entry["name"] for entry in _fetch(COMMITTEES)})
    wanted = fold(query)
    exact = {key: name for key, name in found.items() if fold(name) in {wanted, fold(committee_name(query))}}
    matches = exact or {key: name for key, name in found.items() if wanted in fold(name)}
    if not matches:
        raise LookupError(f"no select committee matching {query!r}")
    if len(matches) > 1:
        raise LookupError(f"{query!r} matches {len(matches)} committees: " + "; ".join(sorted(matches.values())[:15]))
    return next(iter(matches.items()))


def item_detail(item_id: str, stamp: str) -> tuple[dict, dict]:
    """Return (record, raw feed detail) for an id such as Briefing/GUID."""
    kind, guid = item_id.split("/", 1)
    url = f"{CALL}/{guid}" if kind == "CallForSubmissions" else f"{SITE}/api/Data/{guid}" if kind == "SelectCommitteeReport" else f"{SITE}/api/Data/{kind}/{guid}"
    try:
        raw = _fetch(url)
    except nzfetch.FetchError as exc:
        if re.search(r"HTTP 40[04]\b", str(exc)):
            raise LookupError(f"no select-committee item with id {item_id!r}") from exc
        raise
    if not isinstance(raw, dict) or fold(raw.get("id") or raw.get("Id")) != fold(guid):
        raise ValueError("the select-committee feed returned a different item from the one asked for")
    return (normalise_call if kind == "CallForSubmissions" else normalise_item)(raw, stamp), raw


def find_items(text: str, stamp: str, kinds: tuple[str, ...]) -> tuple[list[dict], bool]:
    """Records of these kinds whose public title contains ``text``."""
    phrase = '"' + re.sub(r"^petition:\s*", "", text, flags=re.I).replace('"', " ").strip() + '"'
    found, complete = [], True
    for kind in kinds:
        rows, total = search(kind, {"keyword": phrase}, 1, FEED_PAGE)
        complete = complete and total <= FEED_PAGE
        found += [record for record in (normalise(row, stamp, kind) for row in rows) if fold(text) in fold(record["title"])]
    return found, complete


def run(args: argparse.Namespace, stamp: str) -> dict[str, object]:
    if not 1 <= args.limit <= 100: raise LookupError("--limit must be between 1 and 100")
    page = getattr(args, "page", 1)
    if page < 1: raise LookupError("--page must be 1 or more")
    if args.command == "closing-soon" and not 0 <= args.days <= 366: raise LookupError("--days must be between 0 and 366")
    since = parse_input_date(args.since, "--since") if args.command == "reports" else None
    for text in (getattr(args, "committee", None), getattr(args, "item_id", None), getattr(args, "id", None)):
        if text is not None and not re.search(r"\w", text): raise LookupError("give a name, title or id")
    current = current_parliament()
    parliament = getattr(args, "parliament", None)
    if parliament is not None and not FIRST_PARLIAMENT <= parliament <= current: raise LookupError(f"--parliament must be between {FIRST_PARLIAMENT} and {current}")
    notes = [f"Current Parliament: {current}."]
    url, complete = SEARCH, True

    if args.command == "committees":
        url, rows = COMMITTEES, _fetch(COMMITTEES)
        if not isinstance(rows, list) or not rows: raise ValueError("the select-committee feed listed no committees")
        data = [
            {"id": f"Committee/{row['id']}", "title": row["name"], "committee": row["name"], "parliament": row["parliamentNumber"], "contact_email": row.get("contactEmail") or None,
             "membership": None, "membership_note": "unavailable: the feed does not list committee members", "source_url": COMMITTEES, "retrieved_at": stamp}
            for row in rows
        ]
        notes.append("Committee membership is unavailable: the feed does not list members.")
    elif args.command in {"open-submissions", "closing-soon"}:
        rows, _ = search("submissions", {}, 1, FEED_PAGE)
        data = sorted((normalise(row, stamp, "submissions") for row in rows), key=lambda item: item["closing_at"] or item["closing_date"] or "9")
        closed = sum(item["status"] == "closed" for item in data)
        data = [item for item in data if item["status"] == "open"]
        if closed: notes.append(f"{closed} call(s) the feed still lists have passed their closing time and are left out.")
        undated = sum(item["closing_date"] is None for item in data)
        today = datetime.now(NZ).date()
        if args.command == "closing-soon":
            end = (today + timedelta(days=args.days)).isoformat()
            data = [item for item in data if item["closing_date"] and today.isoformat() <= item["closing_date"] <= end]
        if undated: notes.append(f"{undated} open call(s) have no closing date set" + (" and are not listed here; see open-submissions." if args.command == "closing-soon" else "."))
    elif args.command == "business":
        committee_id, name = resolve_committee(args.committee, parliament)
        notes.append(f"Matched committee: {name}.")
        chosen = parliament or current
        while parliament is None and chosen > FIRST_PARLIAMENT and not _rows("business", {"selectCommittee": committee_id, "parliament": str(chosen)}, 1, 1)[1]:
            chosen -= 1
        if chosen != current and parliament is None:
            notes.append(f"The feed lists no business for this committee in Parliament {current} yet, so this is Parliament {chosen}.")
        rows, total = search("business", {"selectCommittee": committee_id, "parliament": str(chosen)}, page, args.limit)
        data = [normalise(row, stamp, "business") for row in rows]
        return {"data": data, "total": total, "complete": page * args.limit >= total, "url": url, "notes": notes + _old(data, current)}
    elif args.command == "reports":
        filters = {"dateFrom": args.since, **({"parliament": str(parliament)} if parliament else {})}
        rows, total = search("reports", filters, page, args.limit)
        data = [normalise(row, stamp, "reports") for row in rows]
        if any(not item["date"] or item["date"] < since.isoformat() for item in data): raise ValueError("the select-committee feed returned a report from before --since")
        return {"data": data, "total": total, "complete": page * args.limit >= total, "url": url, "notes": notes + _old(data, current, "")}
    else:
        given = args.item_id if args.command == "evidence" else args.id
        raw = None
        if re.fullmatch(rf"[A-Za-z]+/{GUID}", given, re.I):
            record, raw = item_detail(given, stamp); data = [record]
        elif re.fullmatch(GUID, given, re.I):
            raise LookupError("give the whole id as printed, for example Briefing/" + given)
        elif re.search(GUID, given, re.I) or "://" in given:
            raise LookupError("give the id as printed, for example Briefing/GUID, or words from the title; a web address is not searched")
        else:
            data, complete = find_items(given, stamp, ("submissions", "business") if args.command == "evidence" else ("submissions", "business", "reports"))
            if args.command == "evidence":
                exact = [item for item in data if fold(item["title"]) == fold(given)]
                data = [item for item in exact if not item["id"].startswith("CallForSubmissions/")] or exact or data
                if not data: raise LookupError(f"no select-committee item titled {given!r}")
                if len(data) > 1: raise LookupError(f"{given!r} matches {len(data)} items; use one id: " + "; ".join(f"{item['id']} ({item['title'][:60]}, Parliament {item['parliament']})" for item in data[:8]))
            if len(data) == 1:
                record, raw = item_detail(str(data[0]["id"]), stamp); data = [record]
        if args.command == "evidence":
            data = [_with_evidence(data[0], raw, args.limit)]
            shown = data[0]
            if len(shown["evidence"]) < shown["evidence_total"]: notes.append(f"Showing {len(shown['evidence'])} of {shown['evidence_total']} documents; raise --limit for more.")
        if not complete: notes.append("PARTIAL: too many mentions to check them all; use a longer title.")
        complete = complete and all(item.get("evidence_complete", True) for item in data)
        notes += _old(data, current)
    total = len(data)
    if total > args.limit: notes.append(f"Showing {args.limit} of {total}; raise --limit for more.")
    return {"data": data[: args.limit], "total": total, "complete": complete and total <= args.limit, "url": url, "notes": notes}


def _with_evidence(record: dict, raw: dict, limit: int) -> dict[str, object]:
    title = str(raw.get("title") or raw.get("Title"))
    filters = {"keyword": '"' + title.replace('"', " ").strip() + '"', "parliament": str(record["parliament"])}
    rows, mentions = search("evidence", filters, 1, FEED_PAGE)
    matched = [row for row in rows if fold(row.get("subtitle")) == fold(title)]
    return {
        **record, "evidence": [normalise_evidence(row) for row in matched[:limit]], "evidence_total": len(matched),
        "evidence_complete": len(matched) <= limit and mentions <= len(rows),
        "evidence_note": "Submitters' names are left out." + ("" if mentions <= len(rows) else f" PARTIAL: checked {len(rows)} of {mentions} possible matches."),
    }


def _old(data: list[dict], current: int, extra: str = "; whether they were reinstated was not checked") -> list[str]:
    old = sum(item["parliament"] != current for item in data)
    return [f"{old} of the {len(data)} items shown are from an earlier Parliament{extra}."] if old else []


def main() -> int:
    args = parser().parse_args(); stamp = utc_now()
    try:
        found = run(args, stamp)
        envelope = result_envelope(ok=True, source_name="New Zealand Parliament select committees", source_url=found["url"], retrieved_at=stamp, freshness="source-managed; deadlines time-sensitive", query=vars(args), data=found["data"], warnings=found["notes"] + WARNINGS, blocked=False)
        envelope.update(total=found["total"], complete=found["complete"])
        print(json.dumps(envelope if args.json else found["data"], indent=2, ensure_ascii=False, allow_nan=False))
        if not args.json: print("\n".join(f"Note: {note}" for note in found["notes"]), file=sys.stderr)
        return 0
    except LookupError as exc:
        if isinstance(exc, KeyError):
            print(json.dumps({"error": "source_schema_failure", "message": f"missing field {exc}"}), file=sys.stderr); return 6
        print(json.dumps({"error": "invalid_input", "message": str(exc)}, ensure_ascii=False), file=sys.stderr); return 2
    except nzfetch.RateLimited as exc:
        print(json.dumps({"error": "rate_limited", "retry_after": exc.retry_after, "message": str(exc)}), file=sys.stderr); return 4
    except nzfetch.Blocked as exc:
        print(json.dumps({"error": "blocked", "message": str(exc)}), file=sys.stderr); return 4
    except nzfetch.FetchError as exc:
        print(json.dumps({"error": "source_unavailable", "message": str(exc)}), file=sys.stderr); return 5
    except (ValueError, TypeError, AttributeError) as exc:
        print(json.dumps({"error": "source_schema_failure", "message": str(exc)}), file=sys.stderr); return 6


if __name__ == "__main__":
    raise SystemExit(main())
