#!/usr/bin/env python3
"""Look up New Zealand Parliament bills, written questions to ministers, and petitions.

Data sources: Parliament's public JSON feeds (keyless, no login) on
bills.parliament.nz, questions.parliament.nz and petitions.parliament.nz, plus
the current Parliament number from selectcommittees.parliament.nz.

`bills`      searches/lists bills and says which Parliament each belongs to.
`bill`       shows one bill's full detail and its stage timeline.
`questions`  searches written questions and ministers' replies.
`question`   shows one written question by number and year.
`petitions`  searches/lists petitions (petitioners' names are left out).
`petition`   shows one petition's request, status history and responses.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import ssl
import sys
import urllib.parse
from typing import Any

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import parliament_feeds as feeds  # noqa: E402
from parliament_feeds import ApiError, BlockedError, InputError, SchemaError  # noqa: E402

BASE = "https://bills.parliament.nz"
SEARCH_URL = f"{BASE}/api/data/search"
BILL_URL = f"{BASE}/api/data/Bill"
ALLOWED_HOSTS = frozenset({
    "bills.parliament.nz", "petitions.parliament.nz", "questions.parliament.nz", "selectcommittees.parliament.nz",
})
GUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.I)


def _reject_non_finite(token: str) -> Any:
    raise ValueError(f"non-finite JSON constant: {token}")


def _request(url: str, *, payload: dict[str, Any] | None = None, timeout: int = 15) -> Any:
    data = json.dumps(payload, allow_nan=False).encode("utf-8") if payload is not None else None
    host = urllib.parse.urlsplit(url).hostname
    headers = {
        "Accept": "application/json",
        "Origin": f"https://{host}",
        "Referer": f"https://{host}/",
    }
    if data is not None:
        headers["Content-Type"] = "application/json; charset=utf-8"
    ctx = ssl.create_default_context()
    try:
        body = nzfetch.fetch_text(
            url, timeout=timeout, headers=headers, data=data,
            method="POST" if data else "GET", context=ctx,
            allowed_hosts=ALLOWED_HOSTS, expect_json=True,
        )
    except nzfetch.Blocked as e:
        raise BlockedError(f"network error contacting {host}: {e}") from e
    except nzfetch.FetchError as e:
        if re.search(r"validate\.perfdrive\.com|perfdrive\.com|radware", str(e), re.I):
            raise BlockedError(f"network error contacting {host}: {e}") from e
        raise ApiError(str(e), code=5, error_type="upstream_error") from e
    if not body.strip():
        raise SchemaError(f"empty response from {url}")
    try:
        return json.loads(body, parse_constant=_reject_non_finite)
    except (json.JSONDecodeError, ValueError) as e:
        raise SchemaError(f"invalid JSON from {url}: {e}") from e


# ---------------------------------------------------------------------------
# Data access
# ---------------------------------------------------------------------------

def _search_payload(keyword: str | None, scope: str, limit: int, page: int) -> dict[str, Any]:
    # Mirror the fields the bills.parliament.nz front-end sends; missing fields
    # cause the API to 500, so send the full shape with sensible defaults.
    return {
        "id": None,
        "documentPreset": 1,  # 1 = bills (the only dataset this endpoint serves)
        "keyword": keyword or None,
        "selectCommittee": None,
        "status": [],
        "documentTypes": [],
        "documentSubtypes": [],
        "beforeCommittee": None,
        "billStages": [],
        "billTab": "All" if scope == "all" else "Current",
        "billId": None,
        "includeBillStages": True,
        "subject": None,
        "person": None,
        "parliament": None,
        "dateFrom": None,
        "dateTo": None,
        "datePeriod": None,
        "restrictedFrom": None,
        "restrictedTo": None,
        "terminatedReason": None,
        "prettyTerminatedReason": None,
        "terminatedReasons": [],
        "column": 17,      # default sort column used by the site (latest activity)
        "direction": 1,
        "pageSize": max(1, min(limit, 50)),
        "page": max(1, page),
    }


REINSTATEMENT_NOTE = (
    "Whether a bill from an earlier Parliament has been reinstated in the current one was not checked."
)


def parliament_context() -> tuple[int | None, list[str]]:
    """Current Parliament number, or None with a warning when it cannot be confirmed."""
    try:
        return feeds.current_parliament(_request), []
    except ApiError as e:
        return None, [f"The current Parliament number could not be confirmed ({e}), so bills are not marked as from it or not."]


def mark_parliament(bill: dict[str, Any], current: int | None) -> dict[str, Any]:
    value = bill.get("parliament")
    known = current is not None and isinstance(value, (int, str)) and not isinstance(value, bool) and str(value).strip().isdigit()
    return {
        **bill,
        "current_parliament": current,
        "from_current_parliament": _parliament_matches(value, current) if known else None,
        "reinstatement_checked": False,
    }


def with_parliament(data: dict[str, Any]) -> dict[str, Any]:
    """Say which Parliament the listed bills belong to: the site's 'Current' tab keeps old ones."""
    current, warnings = parliament_context()
    rows = [mark_parliament(b, current) for b in data["results"]]
    old = sum(b["from_current_parliament"] is False for b in rows)
    unknown = sum(b["from_current_parliament"] is None for b in rows)
    if old:
        warnings.append(f"{old} of the {len(rows)} bills shown are from an earlier Parliament, not the current one ({current}).")
    if unknown and current is not None:
        warnings.append(f"{unknown} of the {len(rows)} bills shown have no Parliament number.")
    if data["scope"] == "current":
        warnings.append("'current' is the bills website's own label; it does not mean the bill is before the current Parliament.")
    if old or unknown:
        warnings.append(REINSTATEMENT_NOTE)
    return {
        "meta": feeds.meta(SEARCH_URL), **data, "current_parliament": current, "reinstatement_checked": False,
        "from_earlier_parliament": old, "results": rows, "warnings": warnings + [feeds.REUSE_NOTE],
    }


def search_bills(keyword: str | None, scope: str, limit: int, page: int) -> dict[str, Any]:
    if not 1 <= limit <= 50:
        raise InputError("--limit must be between 1 and 50")
    if page < 1:
        raise InputError("--page must be >= 1")
    data = _request(SEARCH_URL, payload=_search_payload(keyword, scope, limit, page))
    if not isinstance(data, dict) or not isinstance(data.get("results"), list):
        raise SchemaError("unexpected bills search response: expected JSON object with 'results' list")
    raw_results = data["results"]
    if any(not isinstance(item, dict) for item in raw_results):
        raise SchemaError("unexpected bills search response: expected objects in 'results'")
    if not raw_results and page > 1 and data.get("totalResults"):
        raise InputError(f"--page {page} is past the last page of {data['totalResults']} bills")
    results = [normalise_summary(b) for b in raw_results]
    return {
        "scope": scope,
        "keyword": keyword,
        "page": data.get("page", page),
        "page_size": data.get("pageSize", limit),
        "total": data.get("totalResults"),
        "count": len(results),
        "results": results,
    }


def get_bill_by_id(bill_id: str) -> dict[str, Any]:
    return _request(f"{BILL_URL}/{urllib.parse.quote(bill_id)}")


def _parliament_matches(value: Any, parliament: int) -> bool:
    if isinstance(value, bool):
        return False
    if isinstance(value, int):
        return value == parliament
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip()) == parliament
    return False


def _describe_candidate(b: dict[str, Any]) -> str:
    return (
        f"{b.get('bill_number') or '?'} (Parliament {b.get('parliament') if b.get('parliament') is not None else '?'}) "
        f"{b.get('title') or '?'} [id {b.get('id') or '?'}]"
    )


def resolve_bill(ref: str, parliament: int | None = None) -> dict[str, Any]:
    """Resolve a bill id (GUID) or bill number (e.g. '324-1') to full detail.

    Bill numbers restart each Parliament and titles can repeat, so a number or
    title that matches more than one bill is an error (exit 2) listing the
    candidates, unless ``parliament`` narrows it to exactly one.
    """
    cleaned = ref.strip()
    if not cleaned:
        raise InputError("bill reference must not be empty")
    if parliament is not None and parliament < 1:
        raise InputError("--parliament must be >= 1")
    bill_id = cleaned
    if not GUID_RE.match(cleaned):
        found = search_bills(cleaned, "all", 20, 1)["results"]
        needle = cleaned.lower()
        exact = [b for b in found if (b.get("bill_number") or "").strip().lower() == needle]
        if not exact:
            exact = [b for b in found if (b.get("title") or "").strip().lower() == needle]
        if parliament is not None:
            exact = [b for b in exact if _parliament_matches(b.get("parliament"), parliament)]
        # The same bill listed twice is not ambiguous; distinct ids are.
        unique: dict[str, dict[str, Any]] = {}
        for b in exact:
            bid = b.get("id")
            if not isinstance(bid, str) or not bid.strip():
                raise SchemaError(f"matched bill {cleaned!r} is missing an id")
            unique.setdefault(bid.strip(), b)
        if not unique:
            scope = f" in Parliament {parliament}" if parliament is not None else ""
            raise InputError(
                f"no exact bill match found for {cleaned!r}{scope}; pass an exact bill number (e.g. '324-1') or GUID, or search with 'bills --keyword'"
            )
        if len(unique) > 1:
            listing = "; ".join(_describe_candidate(b) for b in unique.values())
            raise InputError(
                f"{cleaned!r} matches {len(unique)} bills (bill numbers restart each Parliament): {listing}. "
                "Pass the bill id (GUID) or add --parliament N"
            )
        bill_id = next(iter(unique))
    detail = normalise_detail(get_bill_by_id(bill_id))
    if parliament is not None and not _parliament_matches(detail.get("parliament"), parliament):
        raise InputError(f"bill {cleaned!r} belongs to Parliament {detail.get('parliament')}, not {parliament}")
    return detail


# ---------------------------------------------------------------------------
# Normalisation (the search endpoint is camelCase, detail is PascalCase)
# ---------------------------------------------------------------------------

def page_url(bill_id: str | None) -> str | None:
    return f"{BASE}/v/6/{bill_id}" if bill_id else None


_SUMMARY_STRING_FIELDS = ("id", "title", "billNumber")


def normalise_summary(b: dict[str, Any]) -> dict[str, Any]:
    for field in _SUMMARY_STRING_FIELDS:
        value = b.get(field)
        if value is not None and not isinstance(value, str):
            raise SchemaError(
                f"unexpected bills search response: '{field}' must be a string, got {type(value).__name__}"
            )
    bid = b.get("id")
    return {
        "id": bid,
        "title": b.get("title"),
        "bill_number": b.get("billNumber"),
        "type": b.get("itemType"),          # Government / Member's / Local / Private
        "status": b.get("status") or b.get("billCurrentStageName"),
        "current_stage": b.get("billCurrentStageName"),
        "member": b.get("memberName"),
        "party": b.get("partyName"),
        "parliament": b.get("parliamentNumber"),
        "last_activity": b.get("lastStageDate") or b.get("lastModified") or b.get("date"),
        "url": page_url(bid),
    }


def _date(value: Any) -> Any:
    # Trim ISO timestamps to the date for readability; pass through anything else.
    if isinstance(value, str) and len(value) >= 10 and value[4] == "-":
        return value[:10]
    return value


def normalise_detail(d: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(d, dict):
        raise SchemaError("unexpected bill detail response: expected JSON object")
    bid = d.get("Id")
    title = d.get("Title")
    if not isinstance(bid, str) or not bid.strip() or not isinstance(title, str) or not title.strip():
        raise SchemaError("unexpected bill detail response: missing required 'Id' or 'Title'")
    members = []
    for m in d.get("Members") or []:
        if not isinstance(m, dict):
            continue
        name = m.get("PreferredFormOfAddress") or m.get("DisplayName") or m.get("SortedName")
        if name:
            members.append({"name": name, "party": m.get("PartyName")})
    stages = []
    for s in d.get("Stages") or []:
        if isinstance(s, dict):
            stages.append({"name": s.get("Name") or s.get("StageName"), "date": _date(s.get("Date") or s.get("StageDate"))})
    attachments = []
    for a in d.get("Attachments") or []:
        if isinstance(a, dict):
            attachments.append({"name": a.get("Name") or a.get("Title"), "url": a.get("Url") or a.get("DownloadUrl")})
    committee = d.get("SelectCommitteeInfo")
    if isinstance(committee, dict):
        committee = committee.get("Name") or committee.get("CommitteeName")
    return {
        "id": bid,
        "title": d.get("Title"),
        "bill_number": d.get("BillNumber"),
        "type": d.get("BillTypeName"),
        "status": d.get("BillStatusName"),
        "current_stage": d.get("BillCurrentStageName"),
        "parliament": d.get("ParliamentNumber"),
        "members": members,
        "select_committee": committee,
        "introduced": _date(d.get("IntroducedDate") or d.get("InitiationDate")),
        "first_reading": _date(d.get("FirstReadingDate")),
        "public_submissions": d.get("PublicSubmissionCalled"),
        "description": d.get("Description"),
        "legislation_url": d.get("BillLegislationUrl"),
        "stages": stages,
        "attachments": attachments,
        "url": page_url(bid),
    }


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

def _emit(data: dict[str, Any]) -> int:
    print(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False))
    return 0


def _print_warnings(data: dict[str, Any]) -> None:
    for warning in data["warnings"]:
        print(f"  Note: {warning}")


def _parliament_label(b: dict[str, Any]) -> str:
    number = b.get("parliament") if b.get("parliament") is not None else "not stated"
    if b["from_current_parliament"] is False:
        return f"Parliament: {number} (earlier than the current one, {b['current_parliament']}; reinstatement not checked)"
    if b["from_current_parliament"] is None:
        return f"Parliament: {number} (not compared with the current one)"
    return f"Parliament: {number} (current)"


def cmd_bills(args: argparse.Namespace) -> int:
    scope = "all" if args.all else "current"
    data = with_parliament(search_bills(args.keyword, scope, args.limit, args.page))
    if args.json:
        print(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False))
        return 0
    kw = f" matching {args.keyword!r}" if args.keyword else ""
    total = data["total"]
    label = "bills" if scope == "all" else "bills the site lists as 'current'"
    print(f"{total if total is not None else '?'} {label}{kw} (showing {data['count']}, page {data['page']})")
    print(f"Current Parliament: {data['current_parliament'] or 'not confirmed'}")
    _print_warnings(data)
    for b in data["results"]:
        sponsor = f" — {b['member']} ({b['party']})" if b.get("member") else ""
        num = b.get("bill_number") or "—"
        print(f"\n  [{b.get('type') or '?'}] {num}  {b.get('title')}")
        print(f"    {b.get('current_stage') or b.get('status') or ''}{sponsor}")
        print(f"    {_parliament_label(b)}")
        if b.get("last_activity"):
            print(f"    last activity: {_date(b['last_activity'])}")
        if b.get("url"):
            print(f"    {b['url']}")
    return 0


def cmd_bill(args: argparse.Namespace) -> int:
    found = resolve_bill(args.bill, args.parliament)
    current, warnings = parliament_context()
    bill = mark_parliament(found, current)
    if bill["from_current_parliament"] is not True:
        warnings.append(REINSTATEMENT_NOTE)
    bill = {"meta": feeds.meta(f"{BILL_URL}/{bill['id']}"), **bill, "warnings": warnings + [feeds.REUSE_NOTE]}
    if args.json:
        print(json.dumps(bill, indent=2, ensure_ascii=False, allow_nan=False))
        return 0
    print(f"{bill.get('bill_number') or ''}  {bill.get('title')}")
    print(f"  Type: {bill.get('type')}  |  Status: {bill.get('status')}")
    print(f"  {_parliament_label(bill)}")
    if bill.get("members"):
        names = [f"{m['name']} ({m['party']})" if m.get("party") else m["name"] for m in bill["members"]]
        print("  Member(s): " + ", ".join(names))
    if bill.get("select_committee"):
        print(f"  Select committee: {bill['select_committee']}")
    if bill.get("introduced"):
        print(f"  Introduced: {bill['introduced']}")
    if bill.get("description"):
        print(f"\n  {bill['description'][:500]}")
    if bill.get("stages"):
        print("\n  Stages:")
        for s in bill["stages"]:
            print(f"    {s.get('date') or '          '}  {s.get('name')}")
    if bill.get("attachments"):
        print("\n  Documents:")
        for a in bill["attachments"]:
            print(f"    {a.get('name')}  {a.get('url') or ''}")
    if bill.get("url"):
        print(f"\n  {bill['url']}")
    return 0


def _print_page(data: dict[str, Any], noun: str) -> None:
    print(f"{data['total']} {noun} (showing {data['count']}, page {data['page']} of {data['pages']})")
    _print_warnings(data)


def _print_question(q: dict[str, Any]) -> None:
    print(f"\n  {q['title']}")
    print(f"    released {q['released']}  |  Parliament {q['parliament']}  |  {q['status']}")
    print(f"    Q: {q['question'] or '(no text)'}")
    print(f"    A{' (' + q['minister'] + ')' if q['minister'] else ''}: {q['reply'] or '(no reply in the feed)'}")
    print(f"    {q['url']}")


def cmd_questions(args: argparse.Namespace) -> int:
    data = feeds.search_questions(
        _request, query=args.query, minister=args.minister, member=args.member, date_from=args.date_from,
        date_to=args.date_to, parliament=args.parliament, limit=args.limit, page=args.page,
    )
    if args.json:
        return _emit(data)
    _print_page(data, "written questions")
    for q in data["results"]:
        _print_question(q)
    return 0


def cmd_question(args: argparse.Namespace) -> int:
    data = feeds.get_question(_request, args.number, args.year)
    if args.json:
        return _emit(data)
    _print_question(data)
    _print_warnings(data)
    return 0


def cmd_petitions(args: argparse.Namespace) -> int:
    data = feeds.search_petitions(
        _request, query=args.query, status=args.status, parliament=args.parliament,
        sort=args.sort, limit=args.limit, page=args.page,
    )
    if args.json:
        return _emit(data)
    _print_page(data, "petitions")
    for p in data["results"]:
        print(f"\n  {p['subject']}")
        print(f"    {p['status']}  |  {p['signatures']} signatures  |  closing date {p['closing_date'] or 'not stated'}")
        print(f"    {p['url']}")
    return 0


def cmd_petition(args: argparse.Namespace) -> int:
    data = feeds.get_petition(_request, args.id)
    if args.json:
        return _emit(data)
    print(data["subject"])
    print(f"  {data['status']}  |  {data['signatures']} signatures  |  closing date {data['closing_date'] or 'not stated'}")
    print(f"  Request: {data['request'] or 'not stated'}")
    for step in data["status_history"]:
        print(f"    {step['date'] or 'no date'}  {step['status']}")
    for label, key in (("Select committee", "select_committee"), ("Response due", "response_due"),
                       ("Minister's response", "minister_response_url"), ("Government response", "government_response_url")):
        if data[key]:
            print(f"  {label}: {data[key]}")
    for report in data["reports"]:
        print(f"  Report ({report['status']}, {report['presented_date']}): {report['url']}")
    print(f"  {data['url']}")
    _print_warnings(data)
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        description="Look up New Zealand Parliament bills, written questions to ministers, and petitions."
    )
    sub = ap.add_subparsers(dest="command", required=True)

    p_bills = sub.add_parser("bills", help="search / list bills with the Parliament each belongs to")
    p_bills.add_argument("-k", "--keyword", help="full-text keyword to search bill titles/content")
    p_bills.add_argument("--all", action="store_true", help="include all bills (default: only those the site lists as 'current')")
    p_bills.add_argument("--limit", type=int, default=20, help="max bills to return (1-50, default 20)")
    p_bills.add_argument("--page", type=int, default=1, help="results page (default 1)")
    p_bills.add_argument("--json", action="store_true", help="emit JSON")
    p_bills.set_defaults(func=cmd_bills)

    p_bill = sub.add_parser("bill", help="show one bill's detail and stage timeline")
    p_bill.add_argument("bill", help="bill number (e.g. 324-1) or bill id (GUID)")
    p_bill.add_argument("--parliament", type=int, help="Parliament number (e.g. 54) when a bill number or title repeats across Parliaments")
    p_bill.add_argument("--json", action="store_true", help="emit JSON")
    p_bill.set_defaults(func=cmd_bill)

    p_qs = sub.add_parser("questions", help="search written questions to ministers, with replies")
    p_qs.add_argument("query", nargs="?", help="words to search for; quote a phrase, e.g. '\"emergency housing\"'")
    p_qs.add_argument("--minister", help="minister's name as the feed lists it (not a portfolio)")
    p_qs.add_argument("--member", help="name of the MP who asked")
    p_qs.add_argument("--from", dest="date_from", help="released on or after YYYY-MM-DD")
    p_qs.add_argument("--to", dest="date_to", help="released on or before YYYY-MM-DD")
    p_qs.add_argument("--parliament", type=int, help="Parliament number (47 or later)")
    p_qs.add_argument("--limit", type=int, default=10, help="questions per page (1-50, default 10)")
    p_qs.add_argument("--page", type=int, default=1, help="results page (default 1)")
    p_qs.add_argument("--json", action="store_true", help="emit JSON")
    p_qs.set_defaults(func=cmd_questions)

    p_q = sub.add_parser("question", help="show one written question and its reply")
    p_q.add_argument("number", type=int, help="question number, e.g. 41385")
    p_q.add_argument("year", type=int, help="question year, e.g. 2026")
    p_q.add_argument("--json", action="store_true", help="emit JSON")
    p_q.set_defaults(func=cmd_question)

    p_ps = sub.add_parser("petitions", help="search / list petitions (no search by petitioner)")
    p_ps.add_argument("query", nargs="?", help="topic words to search for")
    p_ps.add_argument("--status", choices=sorted(feeds.PETITION_STATUSES), help="petition status")
    p_ps.add_argument("--parliament", type=int, help="Parliament number (44 or later)")
    p_ps.add_argument("--sort", choices=("date", "signatures"), default="date", help="latest date first (default) or most signatures first")
    p_ps.add_argument("--limit", type=int, default=20, help="petitions per page (1-50, default 20)")
    p_ps.add_argument("--page", type=int, default=1, help="results page (default 1)")
    p_ps.add_argument("--json", action="store_true", help="emit JSON")
    p_ps.set_defaults(func=cmd_petitions)

    p_p = sub.add_parser("petition", help="show one petition's request, status history and responses")
    p_p.add_argument("id", help="petition id from 'petitions' (a GUID)")
    p_p.add_argument("--json", action="store_true", help="emit JSON")
    p_p.set_defaults(func=cmd_petition)

    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except ApiError as e:
        if getattr(args, "json", False):
            print(json.dumps({"error": e.error_type, "message": str(e)}, indent=2, allow_nan=False), file=sys.stderr)
        else:
            print(f"nz-parliament: {e}", file=sys.stderr)
        return e.code


if __name__ == "__main__":
    raise SystemExit(main())
