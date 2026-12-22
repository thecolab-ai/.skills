#!/usr/bin/env python3
"""Search official Hansard sittings, debates and speaker turns through Parliament's JSON feed."""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "lib"))
import nzfetch  # noqa: E402
from hansard_transcript import SITE, STATUS, oral_question_excerpt, parse_transcript, plain_id, public  # noqa: E402
from result_contract import result_envelope, utc_now  # noqa: E402

HOME = f"{SITE}/"
SEARCH = f"{SITE}/api/data/search"
FILTERS = f"{SITE}/api/data/searchFilters"
TRANSCRIPT = f"{SITE}/api/resources/transcript/"
ALLOWED = {"hansard.parliament.nz"}
WARNINGS = [
    "Quote and attribution remain tied to the official transcript.",
    "Do not infer a speaker's position beyond retrieved words and context.",
    "Reuse terms are unconfirmed: Parliament's copyright page could not be read.",
]
GUID = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
FIRST_PARLIAMENT = 47  # earliest in the feed, from February 2003
BILL_SCAN = 1000  # the feed returns at most 1000 rows a page
# Values no record can match. The feed ignores filters it does not know and
# returns everything, so a filter that still returns records is not working.
IMPOSSIBLE = {
    "keyword": "zqxjkvwpqz", "dateFrom": "2100-01-01", "dateTo": "1900-01-01", "parliament": 999, "types": ["zqxjkvwpqz"],
    "members": [{"id": "00000000-0000-0000-0000-000000000009", "name": "none"}],
}


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(description=__doc__); commands = root.add_subparsers(dest="command", required=True)
    helps = {"search": "search debates from 2003 on", "speaker": "list an MP's speeches and questions", "bill": "find debates on a bill"}
    for name, positional in (("search", "query"), ("speaker", "name"), ("bill", "query")):
        child = commands.add_parser(name, help=helps[name]); child.add_argument(positional)
        child.add_argument("--date", dest="sitting_date", help="one sitting, with full text")
        child.add_argument("--sittings", type=int, help="only the latest N sittings (1-20), with full text")
        child.add_argument("--from", dest="date_from", help="sitting date on or after YYYY-MM-DD")
        child.add_argument("--to", dest="date_to", help="sitting date on or before YYYY-MM-DD")
        child.add_argument("--parliament", type=int, help="Parliament number (47 or later)")
        child.add_argument("--page", type=int, default=1); child.add_argument("--limit", type=int, default=50); child.add_argument("--json", action="store_true")
    child = commands.add_parser("debate", help="full text of a debate id"); child.add_argument("id"); child.add_argument("--date", dest="sitting_date"); child.add_argument("--limit", type=int, default=50); child.add_argument("--json", action="store_true")
    child = commands.add_parser("oral-questions", help="oral questions and answers on a sitting date"); child.add_argument("--date", required=True); child.add_argument("--limit", type=int, default=50); child.add_argument("--json", action="store_true")
    child = commands.add_parser("latest", help="latest sittings, or one sitting's transcript"); child.add_argument("--date", dest="sitting_date"); child.add_argument("--limit", type=int, default=50); child.add_argument("--json", action="store_true")
    return root


def _fetch(url: str, payload: dict | None = None):
    headers = {"Accept": "application/json", "Origin": SITE, "Referer": HOME}
    if payload is not None:
        headers["Content-Type"] = "application/json"
    try:
        body = nzfetch.fetch_text(url, timeout=45, allowed_hosts=ALLOWED, headers=headers, expect_json=True, method="GET" if payload is None else "POST", data=None if payload is None else json.dumps(payload).encode())
    except nzfetch.FetchError as exc:
        if isinstance(exc, nzfetch.Blocked):
            raise
        if re.search(r"validate\.perfdrive\.com|perfdrive\.com|radware", str(exc), re.I):
            raise nzfetch.Blocked(f"Hansard redirected to bot-challenge host: {exc}") from exc
        raise
    try:
        return json.loads(body)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Hansard feed did not return JSON from {url}") from exc


def parse_input_date(value: str, option: str) -> date:
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise LookupError(f"{option} must be a valid YYYY-MM-DD date") from exc
    if parsed.isoformat() != value:
        raise LookupError(f"{option} must be a valid YYYY-MM-DD date")
    return parsed


TITLES = {"rt", "hon", "dr", "sir", "dame", "mr", "mrs", "ms", "miss", "madam", "mp"}
PRESIDING = {"speaker", "deputy", "assistant", "chairperson", "temporary", "acting", "clerk", "the"}
PUNCTUATION = str.maketrans({"\u2018": "'", "\u2019": "'", "\u02bc": "'", "\u201c": '"', "\u201d": '"', **dict.fromkeys("\u2010\u2011\u2012\u2013\u2014", "-")})


class ManyMembers(LookupError):
    pass


def fold(value: str) -> str:
    """Lower case, without macrons and with plain quotes and dashes."""
    return "".join(c for c in unicodedata.normalize("NFKD", value.translate(PUNCTUATION)) if not unicodedata.combining(c)).casefold()


def name_tokens(value: str) -> set[str]:
    words = set(re.findall(r"\w+", fold(value)))
    return words - TITLES or words


def phrases(query: str) -> list[str]:
    """Quoted phrases whole, everything else word by word."""
    folded = fold(query)
    quoted = re.findall(r'"([^"]*)"', folded)
    rest = re.sub(r'"[^"]*"', " ", folded).replace('"', " ")
    return [" ".join(part.split()) for part in [*quoted, *rest.split()] if re.search(r"\w", part)]


def _rows(payload: dict) -> tuple[list[dict], int]:
    data = _fetch(SEARCH, payload)
    rows, total = (data.get("value"), data.get("@odata.count")) if isinstance(data, dict) else (None, None)
    if not isinstance(rows, list) or not isinstance(total, int) or isinstance(total, bool) or any(not isinstance(row, dict) for row in rows):
        raise ValueError("Hansard search response lacked its records or count")
    expected = max(0, min(payload["pageSize"], total - (payload["page"] - 1) * payload["pageSize"]))
    if len(rows) != expected:
        raise ValueError(f"Hansard search response is incomplete: {len(rows)} records where {expected} were expected")
    return rows, total


def search_feed(filters: dict, page: int, size: int) -> tuple[list[dict], int]:
    """Search with every filter proven to work, then check the rows against the filters."""
    for name in filters:
        if _rows({name: IMPOSSIBLE[name], "page": 1, "pageSize": 1})[1]:
            raise ValueError(f"the Hansard feed ignored the {name!r} filter, so results would be wrong")
    rows, total = _rows({**filters, "page": page, "pageSize": size})
    people = {person["id"] for person in filters.get("members", [])}
    for row in rows:
        day = str(row.get("sittingDate"))[:10]
        if (
            ("dateFrom" in filters and day < filters["dateFrom"]) or ("dateTo" in filters and day > filters["dateTo"])
            or ("parliament" in filters and row.get("parliamentNumber") != filters["parliament"])
            or ("types" in filters and row.get("documentType") not in filters["types"])
            or (people and row.get("memberId") not in people)
        ):
            raise ValueError(f"the Hansard feed returned a record from {day} outside the filters asked for")
    if total and not rows:
        raise LookupError(f"--page {page} is past the last page")
    return rows, total


def normalise(row: dict, stamp: str) -> dict[str, object]:
    day, title, feed_id = str(row.get("sittingDate"))[:10], row.get("title"), row.get("id")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day) or not isinstance(title, str) or not isinstance(feed_id, str):
        raise ValueError("Hansard search record lacked its id, title or sitting date")
    progress = row.get("progress")
    return {
        "id": day if row.get("documentType") == "Daily" else f"{day}-{feed_id}", "sitting_date": day, "title": title,
        "subtitle": row.get("subtitle") or None, "type": row.get("documentSubtype"), "speaker": row.get("memberName") or None,
        "parliament": row.get("parliamentNumber"), "volume": str(row["volumeNumber"]) if row.get("volumeNumber") else None,
        "transcript_status": STATUS.get(progress, str(progress or "unknown").lower()), "status_as_published": progress,
        "source_url": f"{SITE}/hansard-transcript/{day}", "retrieved_at": stamp,
    }


def sittings(stamp: str, count: int, day: str | None = None) -> tuple[list[dict], int]:
    filters = {"types": ["Daily"], **({"dateFrom": day, "dateTo": day} if day else {})}
    rows, total = search_feed(filters, 1, count)
    return [normalise(row, stamp) for row in rows], total


def load_sitting(sitting_date: str, stamp: str, daily: dict | None = None) -> dict[str, object]:
    if daily is None:
        found, _ = sittings(stamp, 1, sitting_date)
        if not found:
            raise LookupError(f"no Hansard transcript for {sitting_date}: the House did not sit, or it is not published yet")
        daily = found[0]
    html = _fetch(TRANSCRIPT + sitting_date)
    if not isinstance(html, str) or not html.strip():
        raise ValueError(f"the Hansard feed lists a sitting on {sitting_date} but returned no transcript")
    return parse_transcript(html, daily, stamp)


def _filter_record(command: str, args: argparse.Namespace, record: dict[str, object]) -> list[dict[str, object]]:
    if command == "speaker":
        wanted = name_tokens(args.name)
        return [turn for turn in record["turns"] if wanted <= name_tokens(turn["speaker"])]
    needles = phrases(args.query)
    texts = ((item, " ".join(fold(f"{item['section']} {item['title']} {' '.join(item['subheadings'])} {item['text']}").split())) for item in record["debates"])
    return [item for item, text in texts if all(needle in text for needle in needles)]


def check_speaker(args: argparse.Namespace, found: list) -> list:
    """Check that a bounded speaker query identifies one MP or a presiding role."""
    if args.command != "speaker" or name_tokens(args.name) <= PRESIDING | TITLES:
        return found
    people = {frozenset(name_tokens(turn["speaker"])): turn["speaker"] for turn in found}
    if len(people) > 1:
        raise ManyMembers(f"{args.name!r} matches {len(people)} MPs: " + "; ".join(sorted(people.values())[:15]))
    if not people:
        resolve_member(args.name, None)
    return found


def resolve_member(name: str, parliament: int | None) -> list[dict[str, str]]:
    lists = _fetch(FILTERS)
    lists = lists.get("Members") if isinstance(lists, dict) else None
    if not isinstance(lists, dict) or not lists:
        raise ValueError("Hansard filter list had no members")
    wanted = name_tokens(name)
    if not wanted or wanted <= TITLES:
        raise LookupError("give a speaker's name")
    people: dict[str, dict[str, str]] = {}
    for number, entries in lists.items():
        if parliament is None or str(parliament) == str(number):
            for entry in entries:
                tokens = name_tokens(entry["DisplayName"])
                if wanted <= tokens:
                    people.setdefault(" ".join(sorted(tokens)), {})[entry["MemberId"]] = entry["DisplayName"]
    exact = " ".join(sorted(wanted))
    people = {exact: people[exact]} if exact in people else people
    if not people:
        raise LookupError(f"no MP matching {name!r} in the Hansard member list" + (f" for Parliament {parliament}" if parliament else "") + "; presiding officers are only found with --date or --sittings")
    if len(people) > 1:
        raise ManyMembers(f"{name!r} matches {len(people)} MPs: " + "; ".join(sorted({n for ids in people.values() for n in ids.values()})[:15]))
    return [{"id": key, "name": value} for key, value in next(iter(people.values())).items()]


def search_archive(args: argparse.Namespace, stamp: str) -> tuple[list[dict], int, bool, list[str]]:
    filters: dict[str, object] = {}
    if args.date_from: filters["dateFrom"] = args.date_from
    if args.date_to: filters["dateTo"] = args.date_to
    if args.parliament is not None: filters["parliament"] = args.parliament
    notes = ["These are index records without text; run 'debate ID' for the full text."]
    if args.command == "speaker":
        filters["members"] = resolve_member(args.name, args.parliament)
        notes.append("Matched MP: " + "; ".join(sorted({person["name"] for person in filters["members"]})))
        notes.append("Oral questions are listed under the MP who asked, not the minister who answered.")
    else:
        filters["types"] = ["Debate"]
        filters["keyword"] = args.query.translate(PUNCTUATION) if args.command == "search" else '"' + args.query.replace('"', " ").strip() + '"'
    if args.command != "bill":
        rows, total = search_feed(filters, args.page, args.limit)
        return [normalise(row, stamp) for row in rows], total, args.page * args.limit >= total, notes
    # A bill's name is often only mentioned in passing: keep debates headed with it.
    rows, mentions = search_feed(filters, 1, BILL_SCAN)
    needle = fold(args.query).replace('"', " ").strip()
    matches = [normalise(row, stamp) for row in rows if needle in fold(str(row.get("title")))]
    if mentions > len(rows):
        notes.append(f"PARTIAL: only the newest {len(rows)} of {mentions} debates that mention this were checked; narrow with --from, --to or --parliament.")
    if mentions and not matches:
        notes.append(f"No debate is headed with this name, but {mentions} mention(s) it; try 'search'.")
    first = (args.page - 1) * args.limit
    if matches and first >= len(matches):
        raise LookupError(f"--page {args.page} is past the last page")
    return matches[first:first + args.limit], len(matches), first + args.limit >= len(matches) and mentions <= len(rows), notes


def run(args: argparse.Namespace, stamp: str) -> dict[str, object]:
    if not 1 <= args.limit <= 100: raise LookupError("--limit must be between 1 and 100")
    text = getattr(args, "query", None) if hasattr(args, "query") else getattr(args, "name", None)
    if text is not None and not re.search(r"\w", text): raise LookupError("the search text must contain a word or number")
    bounded = getattr(args, "sittings", None)
    if bounded is not None and not 1 <= bounded <= 20: raise LookupError("--sittings must be between 1 and 20")
    if getattr(args, "page", 1) < 1: raise LookupError("--page must be 1 or more")
    chosen = getattr(args, "sitting_date", None) or getattr(args, "date", None)
    for option, value in (("--date", chosen), ("--from", getattr(args, "date_from", None)), ("--to", getattr(args, "date_to", None))):
        if value: parse_input_date(value, option)
    ranged = any(getattr(args, name, None) is not None for name in ("date_from", "date_to", "parliament"))
    if ranged and (chosen or bounded): raise LookupError("use --date or --sittings on their own, not with --from, --to or --parliament")
    if chosen and bounded: raise LookupError("use either --date or --sittings")
    if ranged:
        if args.date_from and args.date_to and args.date_from > args.date_to: raise LookupError("--from must not be after --to")
        if args.parliament is not None and not FIRST_PARLIAMENT <= args.parliament <= 99: raise LookupError(f"--parliament must be {FIRST_PARLIAMENT} or later")
    if getattr(args, "page", 1) > 1 and (chosen or bounded): raise LookupError("--page works on the full archive, not with --date or --sittings")

    if args.command == "latest" and not chosen:
        rows, total = sittings(stamp, args.limit)
        if not rows: raise ValueError("Hansard feed listed no sittings")
        return {"data": rows, "total": total, "complete": len(rows) >= total, "url": SEARCH, "notes": [f"Newest published sitting: {rows[0]['sitting_date']}."]}
    if args.command == "debate":
        given = re.match(r"^(\d{4}-\d{2}-\d{2})(?:-|$)", args.id)
        if given: parse_input_date(given.group(1), "debate ID")
        if given and chosen and given.group(1) != chosen: raise LookupError("--date does not match the date in the debate ID")
        day = chosen or (given.group(1) if given else None)
        if not day: raise LookupError("a debate ID must start with its sitting date, or pass --date")
        record = load_sitting(day, stamp)
        rest = args.id[11:] if given else args.id
        if re.fullmatch(GUID, rest, re.I):
            key = plain_id(rest)
            data = [item for item in record["debates"] if key in item["feed_ids"]] or [item for item in record["debates"] if key == item["section_id"]]
        else:
            data = [item for item in record["debates"] if args.id in {item["id"], record["id"]}]
        if not data: raise LookupError(f"no debate with ID {args.id!r} on {day}")
        return _bounded(data, args.limit, day, [])
    if chosen:
        record = load_sitting(chosen, stamp)
        if args.command == "latest": return {"data": record, "total": 1, "complete": True, "url": TRANSCRIPT + chosen, "notes": [f"Sitting date: {chosen}."]}
        data = oral_question_excerpt(record) if args.command == "oral-questions" else check_speaker(args, _filter_record(args.command, args, record))
        return _bounded(data, args.limit, chosen, [])
    if bounded:
        selected, _ = sittings(stamp, bounded)
        data = [item for daily in selected for item in _filter_record(args.command, args, load_sitting(str(daily["sitting_date"]), stamp, daily))]
        check_speaker(args, data)
        return _bounded(data, args.limit, None, [f"Covered only the latest {len(selected)} sitting(s), {selected[-1]['sitting_date']} to {selected[0]['sitting_date']}."])
    rows, total, complete, notes = search_archive(args, stamp)
    newest, _ = sittings(stamp, 1)
    if not newest: raise ValueError("Hansard feed listed no sittings")
    notes.insert(0, f"Newest published sitting: {newest[0]['sitting_date']} (Parliament {newest[0]['parliament']}).")
    return {"data": rows, "total": total, "complete": complete, "url": SEARCH, "notes": notes}


def _bounded(data: list, limit: int, day: str | None, notes: list[str]) -> dict[str, object]:
    if len(data) > limit: notes = notes + [f"Showing {limit} of {len(data)} matches; raise --limit for more."]
    return {"data": data[:limit], "total": len(data), "complete": len(data) <= limit, "url": TRANSCRIPT + day if day else SEARCH, "notes": notes}


def main() -> int:
    args = parser().parse_args(); stamp = utc_now()
    try:
        found = run(args, stamp)
        data = public(found["data"])
        envelope = result_envelope(ok=True, source_name="New Zealand Parliament Hansard", source_url=found["url"], retrieved_at=stamp, freshness="published sittings; drafts are marked provisional", query=vars(args), data=data, warnings=found["notes"] + WARNINGS, blocked=False)
        envelope.update(total=found["total"], complete=found["complete"])
        print(json.dumps(envelope if args.json else data, indent=2, ensure_ascii=False, allow_nan=False))
        if not args.json:
            print("\n".join(f"Note: {note}" for note in found["notes"]), file=sys.stderr)
        return 0
    except LookupError as exc:
        if isinstance(exc, KeyError):
            print(json.dumps({"error": "source_schema_failure", "message": f"missing field {exc}"}, allow_nan=False), file=sys.stderr); return 6
        print(json.dumps({"error": "invalid_input", "message": str(exc)}, ensure_ascii=False, allow_nan=False), file=sys.stderr); return 2
    except nzfetch.RateLimited as exc:
        print(json.dumps({"error": "rate_limited", "retry_after": exc.retry_after, "message": str(exc)}, allow_nan=False), file=sys.stderr); return 4
    except nzfetch.Blocked as exc:
        print(json.dumps({"error": "blocked", "message": str(exc)}, allow_nan=False), file=sys.stderr); return 4
    except nzfetch.FetchError as exc:
        print(json.dumps({"error": "source_unavailable", "message": str(exc)}, allow_nan=False), file=sys.stderr); return 5
    except (ValueError, TypeError, AttributeError) as exc:
        print(json.dumps({"error": "source_schema_failure", "message": str(exc)}, allow_nan=False), file=sys.stderr); return 6


if __name__ == "__main__":
    raise SystemExit(main())
