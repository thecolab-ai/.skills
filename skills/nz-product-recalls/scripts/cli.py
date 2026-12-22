#!/usr/bin/env python3
"""Search official Product Safety New Zealand recall notices with the site's own search."""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
import time
import urllib.parse
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "lib"))
import nzfetch  # noqa: E402
from product_recalls import (  # noqa: E402
    matches_filter,
    parse_categories,
    parse_detail,
    parse_list,
    parse_total,
    site_terms,
)
from result_contract import result_envelope, utc_now  # noqa: E402

BASE = "https://www.productsafety.govt.nz/recalls"
HOSTS = {"www.productsafety.govt.nz"}
PAGE_SIZE = 12
DEFAULT_MAX_PAGES = 10
MAX_MAX_PAGES = 150
DETAIL_CHECK_LIMIT = 40
DEFAULT_MAX_SECONDS = 40  # scripts/run_skill.py stops a skill after 60 seconds.
WARNINGS = ["Do not infer coverage beyond official identifiers/batches.", "Keep remedy language faithful to the notice."]
EMPTY_WARNING = (
    "No match is not proof that no recall exists. The site matches whole words only, so try the singular or plural, "
    "the brand, or a more general product word, and check the notice list yourself: " + BASE
)
FILTERED = ("search", "supplier", "category", "hazard")


class Unsupported(Exception):
    """The source cannot answer this question."""


def _fetch(url: str) -> str:
    return nzfetch.fetch_text(url, timeout=20, allowed_hosts=HOSTS)


def _detail(row: dict[str, object], retrieved_at: str) -> dict[str, object]:
    url = str(row["source_url"])
    return {**row, **parse_detail(_fetch(url), url, retrieved_at)}


def _details(rows: list[dict[str, object]], retrieved_at: str, deadline: float) -> list[dict[str, object]]:
    """Read notices in order until the time allowed runs out; always read the first."""
    done: list[dict[str, object]] = []
    for row in rows:
        if done and time.monotonic() > deadline:
            break
        done.append(_detail(row, retrieved_at))
    return done


def _iso_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{value!r} is not a YYYY-MM-DD date") from None


def _listing_url(params: dict[str, str], start: int = 0) -> str:
    query = {**params, **({"start": str(start)} if start else {})}
    return BASE + ("?" + urllib.parse.urlencode(query) if query else "")


def _site_page(
    params: dict[str, str], retrieved_at: str, start: int = 0, category: str | None = None,
) -> tuple[int, list[dict[str, object]]]:
    """Fetch one listing page and confirm the site applied the filters we sent."""
    text = _fetch(_listing_url(params, start))
    stated = parse_total(text)
    if (stated["term"] or "").casefold() != params.get("q", "").casefold():
        raise ValueError("Product Safety did not confirm the search words it was given")
    if str(stated["category"]).casefold() != (category or "all categories").casefold():
        raise ValueError("Product Safety did not confirm the category filter it was given")
    rows = parse_list(text, BASE, retrieved_at) if stated["total"] else []
    for row in rows:
        published = date.fromisoformat(str(row["published"])[:10])
        bounds = [_from_site_date(params[key]) if key in params else None for key in ("from", "to")]
        if (bounds[0] and published < bounds[0]) or (bounds[1] and published > bounds[1]):
            raise ValueError("Product Safety returned notices outside the requested dates")
    return int(stated["total"]), rows


def _site_date(value: date) -> str:
    return f"{value.day}/{value.month}/{value.year}"  # The site silently ignores YYYY-MM-DD.


def _from_site_date(value: str) -> date:
    day, month, year = (int(part) for part in value.split("/"))
    return date(year, month, day)


def list_notices(
    params: dict[str, str], retrieved_at: str, max_pages: int, deadline: float, category: str | None = None,
) -> tuple[list[dict[str, object]], dict[str, object]]:
    """Follow the site's pages up to max_pages or the deadline, and say whether that reached the end."""
    total, rows = _site_page(params, retrieved_at, category=category)
    if total and not rows:
        raise ValueError("Product Safety stated a total but listed no notices")
    found = {str(row["id"]): row for row in rows}
    pages = 1
    while pages < min(max_pages, math.ceil(total / PAGE_SIZE)) and time.monotonic() <= deadline:
        _, rows = _site_page(params, retrieved_at, start=pages * PAGE_SIZE, category=category)
        found.update({str(row["id"]): row for row in rows})
        pages += 1
    return list(found.values()), {
        "site_total": total, "listed": len(found), "pages_fetched": pages, "max_pages": max_pages,
        "all_pages_read": len(found) >= total,
    }


def _resolve_category(name: str) -> tuple[str, str]:
    categories = parse_categories(_fetch(BASE))
    wanted = name.casefold().strip().replace("’", "'")
    matches = [label for label in categories if label.casefold() == wanted]
    if not matches and wanted:
        matches = [label for label in categories if wanted in label.casefold()]
    if len(matches) != 1:
        problem = "matches several categories" if matches else "is not a category"
        raise LookupError(f"{name!r} {problem}; choose one of: {'; '.join(sorted(matches or categories))}")
    return matches[0], categories[matches[0]]


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for command, argument in (
        ("latest", None), ("active", None), ("search", "query"), ("supplier", "name"),
        ("category", "name"), ("hazard", "query"), ("recall", "id"),
    ):
        child = commands.add_parser(command)
        if argument:
            child.add_argument(argument)
        child.add_argument("--limit", type=int, default=20, help="notices to return in full, 1-100 (default 20)")
        child.add_argument("--json", action="store_true")
        if command not in {"active", "recall"}:
            child.add_argument(
                "--max-seconds", type=int, default=DEFAULT_MAX_SECONDS,
                help=f"stop starting new requests after this long, 5-900 (default {DEFAULT_MAX_SECONDS})",
            )
        if command in FILTERED:
            if command != "category":
                child.add_argument("--category", dest="category_name", metavar="NAME", help="site category")
            child.add_argument("--from", dest="date_from", type=_iso_date, metavar="YYYY-MM-DD", help="published on or after")
            child.add_argument("--to", dest="date_to", type=_iso_date, metavar="YYYY-MM-DD", help="published on or before")
            child.add_argument("--include-resolved", action="store_true", help="also search recalls the site marks resolved")
            child.add_argument(
                "--max-pages", type=int, default=DEFAULT_MAX_PAGES,
                help=f"result pages to read, {PAGE_SIZE} notices each, 1-{MAX_MAX_PAGES} (default {DEFAULT_MAX_PAGES})",
            )
    return parser


def _summary(row: dict[str, object]) -> dict[str, object]:
    return {key: row[key] for key in ("title", "published", "source_url")}


def run_filtered(
    args: argparse.Namespace, retrieved_at: str, warnings: list[str], deadline: float,
) -> tuple[list[dict[str, object]], dict[str, object], str]:
    if not 1 <= args.max_pages <= MAX_MAX_PAGES:
        raise LookupError(f"--max-pages must be between 1 and {MAX_MAX_PAGES}")
    if args.date_from and args.date_to and args.date_from > args.date_to:
        raise LookupError("--from must not be after --to")
    params: dict[str, str] = {}
    extra: dict[str, object] = {}
    term = "" if args.command == "category" else str(getattr(args, "query", None) or getattr(args, "name", None) or "").strip()
    if args.command != "category":
        if not term:
            raise LookupError("search words must not be empty")
        usable, unusable = site_terms(term)
        if not usable:
            raise Unsupported(
                f"The Product Safety site search cannot find {term!r}: it does not index single characters or codes that mix "
                f"letters and digits. This says nothing about whether a recall exists. Search a brand or product word, or check {BASE}"
            )
        params["q"] = " ".join(usable)
        extra["site_query"] = params["q"]
        if unusable:
            extra["words_not_searched"] = unusable
            warnings.append(
                f"The site cannot search for {', '.join(unusable)}, so these results match only {params['q']!r}. "
                "Check each notice's product identifiers."
            )
    category_name = args.name if args.command == "category" else args.category_name
    category = None
    if category_name is not None:
        category, params["category"] = _resolve_category(category_name)
        extra["site_category"] = category
    if args.date_from:
        params["from"] = _site_date(args.date_from)
    if args.date_to:
        params["to"] = _site_date(args.date_to)
    if args.include_resolved:
        params["resolved"] = "1"

    rows, coverage = list_notices(params, retrieved_at, args.max_pages, deadline, category)
    coverage.update(extra)
    coverage["includes_resolved"] = args.include_resolved
    if not args.include_resolved:
        warnings.append("Recalls the site marks as resolved are left out; add --include-resolved to search them too.")
    if not coverage["all_pages_read"]:
        warnings.append(
            f"PARTIAL: read {coverage['listed']} of the site's {coverage['site_total']} matching notices. "
            f"Raise --max-pages (up to {MAX_MAX_PAGES}) and --max-seconds, or narrow the search."
        )

    if args.command in {"supplier", "hazard"}:
        # The site searches the whole notice, so confirm the word is in the right section.
        checked = _details(rows[:DETAIL_CHECK_LIMIT], retrieved_at, deadline)
        matched = [row for row in checked if matches_filter(row, args.command, term)]
        unconfirmed = [row for row in checked if row not in matched] + rows[len(checked):]
        data = matched[: args.limit]
        coverage.update(
            detail_scanned=len(checked), matched=len(matched), returned=len(data),
            complete=bool(coverage["all_pages_read"]) and len(checked) == len(rows) and len(data) == len(matched),
        )
        coverage["not_returned"] = [_summary(row) for row in matched[args.limit:] + unconfirmed]
        if unconfirmed:
            warnings.append(
                f"{len(unconfirmed)} more notice(s) contain the words but the {args.command} section was not a match or was "
                "not checked; they are listed under coverage.not_returned."
            )
    else:
        data = _details(rows[: args.limit], retrieved_at, deadline)
        coverage.update(
            detail_scanned=len(data), matched=len(rows), returned=len(data),
            complete=bool(coverage["all_pages_read"]) and len(data) == len(rows),
        )
        coverage["not_returned"] = [_summary(row) for row in rows[len(data):]]
        if len(data) < len(rows):
            warnings.append(
                f"{len(rows) - len(data)} more matching notice(s) are listed by title under coverage.not_returned; "
                "raise --limit and --max-seconds for their details."
            )

    if not data:
        coverage["complete"] = False  # The site's index has gaps, so an empty answer is never a full check.
        warnings.append(EMPTY_WARNING)
        if not args.include_resolved and not coverage["site_total"]:
            resolved_total, _ = _site_page({**params, "resolved": "1"}, retrieved_at, category=category)
            coverage["site_total_including_resolved"] = resolved_total
            if resolved_total:
                warnings.append(f"The site does list {resolved_total} resolved notice(s) for this; rerun with --include-resolved.")
    return data, coverage, _listing_url(params)


def _format_human(payload: dict[str, object]) -> str:
    data, query, source = payload["data"], payload["query"], payload["source"]
    coverage = query.get("coverage")
    lines = []
    if coverage:
        lines.append(
            f"Product Safety NZ states {coverage['site_total']} matching notice(s); read {coverage['listed']}, "
            f"showing {len(data)}. Complete: {'yes' if coverage['complete'] else 'NO'}"
        )
    for row in data:
        lines.append(f"- {row['title']} ({row.get('published') or 'date not stated'})")
        for key, label in (("product_identifiers", "Identifiers"), ("supplier", "Supplier"), ("hazard", "Hazard"), ("remedy", "What to do")):
            if row.get(key):
                lines.append(f"  {label}: {row[key]}")
        lines.append(f"  {row['source_url']}")
    for row in (coverage or {}).get("not_returned", []):
        lines.append(f"- (title only) {row['title']} ({row['published'][:10]}) {row['source_url']}")
    lines += [f"Note: {warning}" for warning in payload["warnings"]]
    lines.append(f"Source: {source['url']} (retrieved {source['retrieved_at']})")
    return "\n".join(lines)


def main() -> int:
    args = _parser().parse_args()
    try:
        if not 1 <= args.limit <= 100:
            raise LookupError("--limit must be between 1 and 100")
        if not 5 <= getattr(args, "max_seconds", 5) <= 900:
            raise LookupError("--max-seconds must be between 5 and 900")
        deadline = time.monotonic() + getattr(args, "max_seconds", DEFAULT_MAX_SECONDS)
        retrieved_at = utc_now()
        warnings = list(WARNINGS)
        query = {key: value.isoformat() if isinstance(value, date) else value for key, value in vars(args).items()}
        if args.command == "active":
            raise Unsupported(
                "Product Safety notices do not publish a reliable active/closed status; use latest or search. "
                "By default the site leaves out recalls it marks as resolved."
            )
        if args.command == "recall":
            ident = args.id.strip("/")
            if not re.fullmatch(r"[^\W_][\w.%-]*", ident) or ".." in ident:
                raise LookupError("invalid product recall identifier")
            source_url = BASE + "/" + urllib.parse.quote(ident)
            try:
                data = [parse_detail(_fetch(source_url), source_url, retrieved_at)]
            except nzfetch.FetchError as exc:
                if not str(exc).startswith("HTTP 404 ") or exc.limited:
                    raise
                raise LookupError(f"Product Safety has no notice page with the identifier {ident!r}; use search to find it") from exc
        elif args.command == "latest":
            source_url = BASE
            rows, coverage = list_notices({}, retrieved_at, math.ceil(args.limit / PAGE_SIZE), deadline)
            data = _details(rows[: args.limit], retrieved_at, deadline)
            if len(data) < args.limit:
                warnings.append(f"PARTIAL: stopped after {args.max_seconds} seconds with {len(data)} of {args.limit} notices; raise --max-seconds.")
            query["coverage"] = {**coverage, "returned": len(data), "complete": len(data) >= coverage["site_total"]}
        else:
            data, query["coverage"], source_url = run_filtered(args, retrieved_at, warnings, deadline)
        envelope = result_envelope(ok=True, source_name="Product Safety New Zealand recalls", source_url=source_url, retrieved_at=retrieved_at, freshness="source-managed", query=query, data=data, warnings=warnings, blocked=False)
        print(json.dumps(envelope, indent=2, ensure_ascii=False) if args.json else _format_human(envelope))
        return 0
    except LookupError as exc:
        print(json.dumps({"error": "invalid_input", "message": str(exc)}), file=sys.stderr); return 2
    except Unsupported as exc:
        print(json.dumps({"error": "unsupported_source_surface", "message": str(exc)}), file=sys.stderr); return 7
    except nzfetch.RateLimited as exc:
        print(json.dumps({"error": "rate_limited", "retry_after": exc.retry_after, "message": str(exc)}), file=sys.stderr); return 4
    except nzfetch.Blocked as exc:
        print(json.dumps({"error": "blocked", **({"retry_after": exc.retry_after} if exc.retry_after else {}), "message": str(exc)}), file=sys.stderr); return 4
    except nzfetch.FetchError as exc:
        print(json.dumps({"error": "source_unavailable", **({"retry_after": exc.retry_after} if exc.retry_after else {}), "message": str(exc)}), file=sys.stderr); return 5
    except ValueError as exc:
        wait = nzfetch.earlier_wait()
        print(json.dumps({"error": "source_schema_failure", **({"retry_after": wait} if wait else {}), "message": str(exc)}), file=sys.stderr); return 6


if __name__ == "__main__":
    raise SystemExit(main())
