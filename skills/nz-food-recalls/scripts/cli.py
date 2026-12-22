#!/usr/bin/env python3
"""Query official MPI food-recall notices."""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "lib"))
import nzfetch  # noqa: E402
from mpi_food_recalls import parse_detail, parse_list  # noqa: E402
from result_contract import result_envelope, utc_now  # noqa: E402

BASE = "https://www.mpi.govt.nz/food-safety-home/food-recalls-and-complaints/recalled-food-products"
HOSTS = {"www.mpi.govt.nz"}
RECALL_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,160}$")
SEARCH_FIELDS = (
    "title",
    "product_information",
    "package_and_batch",
    "allergen_or_hazard",
    "distribution",
    "consumer_action",
    "contact",
    "updated",
    "year",
)
BRAND_FIELDS = ("title", "product_information", "package_and_batch", "contact", "distribution")
WARNINGS = ["This reports what MPI publishes. It is not medical advice.", "Do not infer coverage outside the listed batch/date scope.", "Preserve exact allergen names and official consumer actions."]
EMPTY_WARNING = f"No match is not proof that no recall exists. Check MPI's official list: {BASE}"
BLOCKED_HELP = f"MPI's website often blocks automated access. This says nothing about whether a recall exists. Open the official list in a browser: {BASE}"


def _matches_term(row: dict[str, object], command: str, term: str) -> bool:
    needle = term.casefold()
    if command == "allergen":
        val = row.get("allergen_or_hazard")
        return isinstance(val, str) and needle in val.casefold()
    fields = BRAND_FIELDS if command == "brand" else SEARCH_FIELDS
    parts = [str(row[f]) for f in fields if row.get(f) is not None]
    return needle in " ".join(parts).casefold()


def _format_human(rows: list[dict[str, object]], notes: list[str]) -> str:
    """`notes` say what was not checked or not shown, so they come first, hit or not."""
    lines = [f"Note: {note}" for note in notes]
    if not rows:
        return "\n".join([*lines, f"No matching notice found in what was checked. {EMPTY_WARNING}"])
    lines.append(f"MPI food recalls: {len(rows)} notice(s)")
    for row in rows:
        year = f" ({row['year']})" if row.get("year") else ""
        lines.append(f"- {row.get('title')}{year}")
        if row.get("allergen_or_hazard"):
            lines.append(f"  Hazard/allergen: {row['allergen_or_hazard']}")
        if row.get("product_information"):
            lines.append(f"  Product: {row['product_information']}")
        if row.get("consumer_action"):
            lines.append(f"  Action: {row['consumer_action']}")
        if row.get("source_url"):
            lines.append(f"  Source: {row['source_url']}")
    return "\n".join(lines)


def _detail(row: dict[str, object], retrieved_at: str) -> dict[str, object]:
    url = str(row["source_url"])
    return {**row, **parse_detail(nzfetch.fetch_text(url, timeout=20, browser_headers=False, allowed_hosts=HOSTS), url, retrieved_at)}


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("active", "latest"):
        child = commands.add_parser(command); child.add_argument("--limit", type=int, default=20); child.add_argument("--json", action="store_true")
    for command, argument in (("search", "query"), ("allergen", "name"), ("brand", "name"), ("recall", "id")):
        child = commands.add_parser(command); child.add_argument(argument); child.add_argument("--limit", type=int, default=20); child.add_argument("--json", action="store_true")
    return parser


def main() -> int:
    args = _parser().parse_args()
    try:
        if not 1 <= args.limit <= 100:
            raise LookupError("--limit must be between 1 and 100")
        term = getattr(args, "query", None) if args.command == "search" else getattr(args, "name", None)
        if term is not None and not term.strip():
            raise LookupError("search term must not be empty")
        retrieved_at = utc_now()
        warnings, partial = list(WARNINGS), []
        query = vars(args).copy()
        if args.command == "recall":
            ident = args.id.strip().strip("/")
            if not ident or ident in {".", ".."} or ".." in ident or not RECALL_ID_RE.fullmatch(ident):
                raise LookupError("invalid MPI recall identifier")
            url = BASE + "/" + urllib.parse.quote(ident)
            data = [parse_detail(nzfetch.fetch_text(url, timeout=20, browser_headers=False, allowed_hosts=HOSTS), url, retrieved_at)]
        else:
            rows = parse_list(nzfetch.fetch_text(BASE, timeout=20, browser_headers=False, allowed_hosts=HOSTS), BASE, retrieved_at)
            scan_limit = args.limit if args.command == "latest" else min(100, max(20, args.limit * 4))
            scan_limit = min(len(rows), scan_limit)
            if args.command != "latest":
                query["coverage"] = {"listed": len(rows), "detail_scanned": scan_limit, "complete": scan_limit == len(rows)}
                if scan_limit < len(rows):
                    partial.append(f"PARTIAL: only the newest {scan_limit} of {len(rows)} listed notices were read, so older recalls may be missing. A higher --limit reads more, up to 100.")
            detailed = [_detail(row, retrieved_at) for row in rows[:scan_limit]]
            if args.command == "active":
                if detailed and all(row.get("active") is None for row in detailed):
                    raise RuntimeError("MPI does not publish an active/closed status on these notices; use latest or search")
                detailed = [row for row in detailed if row.get("active") is True]
            elif term is not None:
                detailed = [row for row in detailed if _matches_term(row, args.command, term.strip())]
            data = detailed[: args.limit]
            if "coverage" in query:
                query["coverage"].update(matched=len(detailed), returned=len(data))
                if len(data) < len(detailed):
                    query["coverage"]["complete"] = False
                    partial.append(f"PARTIAL: {len(detailed)} notices matched and {len(data)} are shown. Raise --limit to see the rest.")
            warnings += partial
            if not data:
                warnings.append(EMPTY_WARNING)
                if "coverage" in query:
                    query["coverage"]["complete"] = False
        envelope = result_envelope(ok=True, source_name="MPI recalled food products", source_url=BASE, retrieved_at=retrieved_at, freshness="source-managed", query=query, data=data, warnings=warnings, blocked=False)
        if args.json:
            print(json.dumps(envelope, indent=2, ensure_ascii=False, allow_nan=False))
        else:
            print(_format_human(data, partial))
        return 0
    except LookupError as exc:
        print(json.dumps({"error": "invalid_input", "message": str(exc)}, allow_nan=False), file=sys.stderr); return 2
    except RuntimeError as exc:
        print(json.dumps({"error": "unsupported_source_surface", "message": str(exc)}, allow_nan=False), file=sys.stderr); return 7
    except nzfetch.RateLimited as exc:
        print(json.dumps({"error": "rate_limited", "retry_after": exc.retry_after, "message": f"{exc}. {BLOCKED_HELP}"}, allow_nan=False), file=sys.stderr); return 4
    except nzfetch.Blocked as exc:
        print(json.dumps({"error": "blocked", **({"retry_after": exc.retry_after} if exc.retry_after else {}), "message": f"{exc}. {BLOCKED_HELP}"}, allow_nan=False), file=sys.stderr); return 4
    except nzfetch.FetchError as exc:
        print(json.dumps({"error": "source_unavailable", **({"retry_after": exc.retry_after} if exc.retry_after else {}), "message": str(exc)}, allow_nan=False), file=sys.stderr); return 5
    except ValueError as exc:
        wait = nzfetch.earlier_wait()
        print(json.dumps({"error": "source_schema_failure", **({"retry_after": wait} if wait else {}), "message": str(exc)}, allow_nan=False), file=sys.stderr); return 6


if __name__ == "__main__":
    raise SystemExit(main())
