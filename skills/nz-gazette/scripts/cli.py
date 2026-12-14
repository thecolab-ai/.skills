#!/usr/bin/env python3
"""Search and retrieve official New Zealand Gazette notices."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "lib"))

import nzfetch  # noqa: E402
from gazette_notices import (  # noqa: E402
    next_search_url,
    normalize_notice_id,
    notice_type_codes,
    parse_notice,
    parse_search,
)
from result_contract import result_envelope, utc_now  # noqa: E402

SEARCH_URL = "https://gazette.govt.nz/home/search"
ALLOWED_HOSTS = {"gazette.govt.nz"}
MAX_SEARCH_PAGES = 10
WARNINGS = [
    "Notice retrieval is not legal advice and does not determine legal effect.",
    "Check the official record for amendments, revocations and corrected notices.",
]


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(description=__doc__)
    commands = root.add_subparsers(dest="command", required=True)
    for name, positional in (("search", "query"), ("notice", "id"), ("under-act", "act_name"), ("category", "name")):
        child = commands.add_parser(name)
        child.add_argument(positional)
        child.add_argument("--limit", type=int, default=20)
        child.add_argument("--json", action="store_true")
    latest = commands.add_parser("latest")
    latest.add_argument("--limit", type=int, default=20)
    latest.add_argument("--json", action="store_true")
    ranged = commands.add_parser("date")
    ranged.add_argument("--from", dest="from_date", required=True)
    ranged.add_argument("--to", dest="to_date", required=True)
    ranged.add_argument("--limit", type=int, default=20)
    ranged.add_argument("--json", action="store_true")
    return root


def fetch(url: str) -> str:
    return nzfetch.fetch_text(url, timeout=25, allowed_hosts=ALLOWED_HOSTS)


def parse_input_date(value: str, option: str) -> date:
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise LookupError(f"{option} must be a valid YYYY-MM-DD date") from exc
    if parsed.isoformat() != value:
        raise LookupError(f"{option} must be a valid YYYY-MM-DD date")
    return parsed


def fetch_search_results(first_url: str, limit: int, retrieved_at: str) -> list[dict[str, object]]:
    results: list[dict[str, object]] = []
    seen_ids: set[str] = set()
    visited_urls: set[str] = set()
    url: str | None = first_url
    first_page_size: int | None = None

    for _ in range(MAX_SEARCH_PAGES):
        if not url or url in visited_urls:
            break
        visited_urls.add(url)
        html = fetch(url)
        page_rows = parse_search(html, url, retrieved_at)
        if not page_rows:
            break
        if first_page_size is None:
            first_page_size = len(page_rows)
        added = 0
        for row in page_rows:
            notice_id = str(row["id"])
            if notice_id in seen_ids:
                continue
            seen_ids.add(notice_id)
            results.append(row)
            added += 1
            if len(results) >= limit:
                return results
        if added == 0 or len(page_rows) < first_page_size:
            break
        url = next_search_url(html, url, allowed_hosts=ALLOWED_HOSTS)

    return results


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    retrieved_at = utc_now()
    try:
        if not 1 <= args.limit <= 100:
            raise LookupError("--limit must be between 1 and 100")
        if args.command == "date":
            from_date = parse_input_date(args.from_date, "--from")
            to_date = parse_input_date(args.to_date, "--to")
            if from_date > to_date:
                raise LookupError("--from must not be after --to")
        if args.command == "notice":
            ident = normalize_notice_id(args.id)
            source_url = f"https://gazette.govt.nz/notice/id/{ident}"
            data: object = parse_notice(fetch(source_url), source_url, retrieved_at)
        else:
            params: dict[str, object] = {"sortField": "publish_date", "sortOrder": "desc"}
            if args.command == "search":
                query = args.query.strip()
                if not query:
                    raise LookupError("search query must not be empty")
                params["keyword"] = query
            elif args.command == "under-act":
                act_name = args.act_name.strip()
                if not act_name:
                    raise LookupError("act name must not be empty")
                params["act"] = act_name
            elif args.command == "category":
                needle = args.name.strip().casefold()
                if not needle:
                    raise LookupError("category name must not be empty")
                form = fetch(SEARCH_URL)
                codes = notice_type_codes(form)
                code = codes.get(needle)
                if not code:
                    matches = [value for label, value in codes.items() if needle in label]
                    if len(matches) != 1:
                        raise LookupError("unknown or ambiguous Gazette notice category")
                    code = matches[0]
                params["noticeType[]"] = code
            elif args.command == "date":
                params.update({"dateStart": args.from_date, "dateEnd": args.to_date})
            source_url = f"{SEARCH_URL}?{urlencode(params, doseq=True)}"
            data = fetch_search_results(source_url, args.limit, retrieved_at)
        envelope = result_envelope(
            ok=True, source_name="New Zealand Gazette", source_url=source_url,
            retrieved_at=retrieved_at, freshness="continuously published", query=vars(args),
            data=data, warnings=WARNINGS, blocked=False,
        )
        if args.json:
            print(json.dumps(envelope, indent=2, ensure_ascii=False, allow_nan=False))
        elif isinstance(data, list):
            for row in data:
                print(f"{row['published_on']} | {row['id']} | {row['title']}\n  {row['source_url']}")
            if not data:
                print("No matching official Gazette notices.")
        else:
            print(f"{data['published_on']} | {data['id']} | {data['title']}\n{data['text']}\n{data['source_url']}")
        return 0
    except LookupError as exc:
        print(json.dumps({"error": "invalid_input", "message": str(exc)}, allow_nan=False), file=sys.stderr)
        return 2
    except ValueError as exc:
        print(json.dumps({"error": "invalid_input_or_source_schema", "message": str(exc)}, allow_nan=False), file=sys.stderr)
        return 6
    except nzfetch.RateLimited as exc:
        print(json.dumps({"error": "rate_limited", "retry_after": exc.retry_after, "message": str(exc)}, allow_nan=False), file=sys.stderr)
        return 4
    except nzfetch.Blocked as exc:
        print(json.dumps({"error": "blocked", "message": str(exc)}, allow_nan=False), file=sys.stderr)
        return 4
    except nzfetch.FetchError as exc:
        print(json.dumps({"error": "source_unavailable", "message": str(exc)}, allow_nan=False), file=sys.stderr)
        return 5


if __name__ == "__main__":
    raise SystemExit(main())
