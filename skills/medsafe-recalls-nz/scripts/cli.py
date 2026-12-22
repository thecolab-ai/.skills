#!/usr/bin/env python3
"""Search Medsafe's official medicine and medical-device recall database."""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.parse
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "lib"))
import cli_args  # noqa: E402
import nzfetch  # noqa: E402
from medsafe_recalls import (  # noqa: E402
    match_brand,
    name_words,
    parse_detail,
    parse_products,
    parse_results,
    select_ingredient_products,
)
from result_contract import result_envelope, utc_now  # noqa: E402

BASE = "https://www.medsafe.govt.nz/hot/Recalls/"
SEARCH = BASE + "RecallSearch.asp"
PRODUCT_SEARCH = "https://www.medsafe.govt.nz/DbSearch/"
HOSTS = {"www.medsafe.govt.nz"}
DEFAULT_MAX_SECONDS = 40  # scripts/run_skill.py stops a skill after 60 seconds.
WARNINGS = [
    "This reports what Medsafe publishes. It is not medical advice.",
    "Recall retrieval is not medical advice; do not stop a medicine without professional guidance unless the official notice directs it.",
    "Preserve exact batch, lot, model and software-version scope.",
]
EMPTY_WARNING = (
    "No match is not proof that no recall exists. Medsafe's database starts at 1 July 2012, lists brand names rather than "
    "ingredients, and may use another spelling. Check " + SEARCH + " or ask a pharmacist, or Healthline on 0800 611 116."
)


def fetch_search(kind: str = "All", term: str = "") -> str:
    data = urllib.parse.urlencode({"optType": kind, "txtName": term, "Ingredients": "", "txtDateFrom": "1 Jul 2012", "txtDateTo": "", "cmdSearch": "Search"}).encode()
    return nzfetch.fetch_text(SEARCH, timeout=30, data=data, method="POST", headers={"Content-Type": "application/x-www-form-urlencoded"}, allowed_hosts=HOSTS)


def list_recalls(kind: str, term: str, retrieved_at: str) -> list[dict[str, object]]:
    text = fetch_search(kind, term)
    rows = parse_results(text, SEARCH, retrieved_at)
    # The results heading repeats the search. If it doesn't, the form ignored us.
    heading = re.search(r'<h3[^>]*id="results"[^>]*>(.*?)</h3>', text, re.S | re.I)
    if term and not (heading and "".join(name_words(term)) in "".join(name_words(heading.group(1)))):
        raise ValueError("Medsafe did not confirm the recall search term it was given")
    if not term and not rows:
        raise ValueError("Medsafe returned an empty recall database")
    return rows


def _product_url(field: str, term: str) -> str:
    return PRODUCT_SEARCH + "?" + urllib.parse.urlencode({"qry": "Product", field: term})


def lookup_brands(term: str) -> dict[str, object]:
    """Ask Medsafe's product search which brands contain an ingredient, and what a brand used to be called."""
    urls = {field: _product_url(field, term) for field in ("ingr", "brand")}
    found = {field: parse_products(nzfetch.fetch_text(url, timeout=30, allowed_hosts=HOSTS)) for field, url in urls.items()}
    by_ingredient, excluded = select_ingredient_products(found["ingr"], term)
    by_brand = [item for item in found["brand"] if item["active_ingredients"] not in excluded]
    brands: dict[str, dict[str, object]] = {}
    for product in by_ingredient + by_brand:
        for name in product["names"]:
            brands.setdefault(" ".join(name_words(name)), {"brand": name, "active_ingredients": product["active_ingredients"]})
    brands.pop("", None)
    return {
        "status": "found" if brands else "no_products",
        "source_urls": list(urls.values()),
        "products_with_ingredient": len(by_ingredient),
        "products_with_brand_name": len(by_brand),
        "brands": sorted(brands.values(), key=lambda item: str(item["brand"]).casefold()),
        "other_ingredients_excluded": excluded,
    }


def compare_brands(
    rows: list[dict[str, object]], brands: list[dict[str, object]], term: str,
) -> tuple[dict[tuple[str, str], dict[str, object]], list[dict[str, object]]]:
    """Return recalls that carry a whole brand name, and recalls that only share a brand's first word."""
    matched: dict[tuple[str, str], dict[str, object]] = {}
    similar = []
    first_words = {words[0] for words in (name_words(str(item["brand"])) for item in brands) if len(words[0]) >= 4}
    first_words -= set(name_words(term))
    for row in rows:
        for item in brands:
            how = match_brand(str(row["brand"]), str(item["brand"]))
            current = matched.get(_key(row))
            if how and (current is None or (how == "same_name" and current["basis"] != "same_name")):
                matched[_key(row)] = {"basis": how, **item}
        if _key(row) not in matched and first_words & set(name_words(str(row["brand"]))[:1]):
            similar.append(_summary(row))
    return matched, similar


def _key(row: dict[str, object]) -> tuple[str, str]:
    """One notice (one ID) can be listed under several brand names."""
    return str(row["id"]), str(row["brand"])


def _summary(row: dict[str, object]) -> dict[str, object]:
    return {key: row[key] for key in ("brand", "date_commenced", "recall_action", "source_url")}


def _commenced(row: dict[str, object]) -> datetime:
    try:
        return datetime.strptime(str(row["date_commenced"]), "%d/%m/%Y")
    except ValueError:
        return datetime.min


def _fetch_detail(row: dict[str, object], retrieved_at: str) -> dict[str, object]:
    source_url = str(row["source_url"])
    detail = parse_detail(nzfetch.fetch_text(source_url, timeout=20, allowed_hosts=HOSTS), source_url, retrieved_at)
    return {**row, **detail}


def matches_term(record: dict[str, object], term: str) -> bool:
    needle = term.casefold()
    for key, value in record.items():
        if key in {"source_url", "retrieved_at"} or value is None:
            continue
        if needle in str(value).casefold():
            return True
    return False


def find_recalls(
    args: argparse.Namespace, term: str, retrieved_at: str, warnings: list[str], deadline: float,
) -> tuple[list[dict[str, object]], dict[str, object]]:
    kind = {"medicine": "Medicine", "device": "Device"}.get(args.command, "All")
    # Medsafe's own search compares the term with recall brand names only.
    candidates = {_key(row): row for row in list_recalls(kind, term, retrieved_at)}
    reasons: dict[tuple[str, str], dict[str, object]] = {key: {"basis": "recall_name_search"} for key in candidates}
    listing = list_recalls("Medicine", "", retrieved_at) if kind == "Medicine" else None
    coverage: dict[str, object] = {"database_starts": "2012-07-01"}
    similar: list[dict[str, object]] = []
    lookup: dict[str, object] = {"status": "not_applicable"}
    if kind != "Device" and len("".join(name_words(term))) < 3:
        lookup = {"status": "skipped"}
        warnings.append("The words are too short to look up as an ingredient, so only recall names were searched.")
    elif kind != "Device":
        try:
            lookup = lookup_brands(term)
        except (nzfetch.FetchError, ValueError) as exc:
            if not candidates:
                raise
            lookup = {"status": "failed", "message": str(exc)}
            wait = getattr(exc, "retry_after", None) or nzfetch.earlier_wait()
            if wait:
                lookup["retry_after"] = wait
            warnings.append("PARTIAL: Medsafe's product search failed, so recalls under other brand names of this medicine were not checked."
                            + (f" It asked for a wait before trying again (retry after: {wait})." if wait else ""))
    brands = lookup.pop("brands", [])
    if brands:
        listing = listing or list_recalls("Medicine", "", retrieved_at)
        by_brand, similar = compare_brands(listing, brands, term)
        rows_by_key = {_key(row): row for row in listing}
        for key, reason in by_brand.items():
            candidates.setdefault(key, rows_by_key[key])
            reasons[key] = {**reason, "basis": reasons[key]["basis"] if key in reasons else reason["basis"]}
        similar = [row for row in similar if row["source_url"] not in {item["source_url"] for item in candidates.values()}]
        lookup["brands_checked"] = [item["brand"] for item in brands]
        lookup["recalls_compared"] = len(listing)
    elif lookup["status"] == "no_products" and kind == "Medicine":
        warnings.append(
            "Medsafe's product search has no medicine with this ingredient or brand name, so no other brand names could be checked. "
            "Check the spelling, or that it is the name used in New Zealand."
        )
    coverage["ingredient_lookup"] = lookup
    if lookup.get("other_ingredients_excluded"):
        warnings.append(f"Brands of these were not checked, because {term!r} is only part of the ingredient's name: {'; '.join(lookup['other_ingredients_excluded'])}.")

    rows = sorted(candidates.values(), key=_commenced, reverse=True)
    data: list[dict[str, object]] = []
    if rows:
        for row in rows[: args.limit]:
            if data and time.monotonic() > deadline:
                break
            data.append({**_fetch_detail(row, retrieved_at), "matched_on": reasons[_key(row)]})
        coverage.update(
            listed=len(listing) if listing else len(rows), detail_scanned=len(data), matched=len(rows), returned=len(data),
            complete=len(data) == len(rows) and lookup["status"] in {"found", "no_products", "not_applicable"},
            not_returned=[_summary(row) for row in rows[len(data):]],
        )
        if len(data) < len(rows):
            warnings.append(f"{len(rows) - len(data)} more matching recall(s) are listed under coverage.not_returned; raise --limit and --max-seconds.")
    else:
        # Batch numbers, product codes and issue text appear only on the detail pages.
        listing = listing if listing and kind == "Medicine" else list_recalls(kind, "", retrieved_at)
        scanned = 0
        for row in listing[: min(100, max(20, args.limit * 4))]:
            if len(data) >= args.limit or (scanned and time.monotonic() > deadline):
                break
            detailed = _fetch_detail(row, retrieved_at)
            scanned += 1
            if matches_term(detailed, term):
                data.append({**detailed, "matched_on": {"basis": "detail_text"}})
        coverage.update(
            listed=len(listing), detail_scanned=scanned, matched=len(data), returned=len(data),
            complete=bool(data) and scanned == len(listing) and lookup["status"] != "skipped", not_returned=[],
        )
        if scanned < len(listing):
            warnings.append(f"Detail-field search inspected the newest {scanned} of {len(listing)} listed recalls; an empty result is not exhaustive.")
    if listing:
        coverage["newest_recall_listed"] = max(listing, key=_commenced)["date_commenced"]
    if similar:
        coverage["similar_names_not_matched"] = similar
        warnings.append(f"{len(similar)} recall(s) share a brand's first word but not its whole name; see coverage.similar_names_not_matched.")
    if not data:
        warnings.append(EMPTY_WARNING)
    return data, coverage


def _format_human(payload: dict[str, object]) -> str:
    source = payload["source"]
    coverage = payload["query"].get("coverage", {})
    lines = []
    if coverage:
        lines.append(f"Medsafe recalls: {coverage['matched']} matched, showing {len(payload['data'])}. Complete: {'yes' if coverage['complete'] else 'NO'}")
        checked = coverage["ingredient_lookup"].get("brands_checked")
        if checked:
            lines.append(f"Brand names checked: {', '.join(checked)}")
    for row in payload["data"]:
        lines.append(f"- {row.get('brand') or row.get('brand_name')} ({row['date_commenced']}): {row.get('recall_action') or 'action not stated'}")
        for key, label in (("dose_form_strength", "Form and strength"), ("affected", "Affected"), ("issue", "Issue"), ("level_of_recall", "Level"), ("recalling_organisation", "Recalled by")):
            if row.get(key):
                lines.append(f"  {label}: {row[key]}")
        if row.get("matched_on", {}).get("brand"):
            lines.append(f"  Matched on brand {row['matched_on']['brand']} ({row['matched_on']['active_ingredients']})")
        lines.append(f"  {row['source_url']}")
    for key, label in (("not_returned", "also matched"), ("similar_names_not_matched", "similar name only")):
        lines += [f"- ({label}) {row['brand']} ({row['date_commenced']}) {row['source_url']}" for row in coverage.get(key, [])]
    lines += [f"Note: {warning}" for warning in payload["warnings"]]
    lines.append(f"Source: {source['url']} (retrieved {source['retrieved_at']})")
    return "\n".join(lines)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    child = commands.add_parser("latest", help="newest recalls"); child.add_argument("--limit", type=int, default=20); child.add_argument("--json", action="store_true")
    for command, argument in (("search", "query"), ("medicine", "name"), ("device", "name"), ("recall", "id")):
        child = commands.add_parser(command); child.add_argument(argument); child.add_argument("--limit", type=int, default=20); child.add_argument("--json", action="store_true")
        if command != "recall":
            child.add_argument("--max-seconds", type=int, default=DEFAULT_MAX_SECONDS, help=f"stop opening more notices after this long, 5-900 (default {DEFAULT_MAX_SECONDS})")
    return parser


def main() -> int:
    args = cli_args.parse(_parser(), refuse=cli_args.refuse_as_json)
    try:
        if not 1 <= args.limit <= 100:
            raise LookupError("--limit must be between 1 and 100")
        if not 5 <= getattr(args, "max_seconds", 5) <= 900:
            raise LookupError("--max-seconds must be between 5 and 900")
        deadline = time.monotonic() + getattr(args, "max_seconds", DEFAULT_MAX_SECONDS)
        retrieved_at = utc_now()
        warnings = list(WARNINGS)
        query = vars(args).copy()
        source_url = SEARCH
        if args.command == "recall":
            ident = args.id.strip()
            if not ident or not ident.isdigit():
                raise LookupError("Medsafe recall ID must be numeric")
            source_url = BASE + "RecallDetail.asp?ID=" + urllib.parse.quote(ident)
            text = nzfetch.fetch_text(source_url, timeout=20, allowed_hosts=HOSTS)
            try:
                data = [parse_detail(text, source_url, retrieved_at)]
            except ValueError as exc:
                raise ValueError(f"{exc}. Either Medsafe has no recall with ID {ident}, or its page has changed; this is not proof that no recall exists") from exc
        elif args.command == "latest":
            rows = list_recalls("All", "", retrieved_at)
            data = rows[: args.limit]
        else:
            term = (args.query if args.command == "search" else args.name).strip()
            if not name_words(term):
                raise LookupError("search term must contain a letter or number")
            data, query["coverage"] = find_recalls(args, term, retrieved_at, warnings, deadline)
        payload = result_envelope(ok=True, source_name="Medsafe Online Recalls Database", source_url=source_url, retrieved_at=retrieved_at, freshness="source-managed", query=query, data=data, warnings=warnings, blocked=False)
        print(json.dumps(payload, indent=2, ensure_ascii=False) if args.json else _format_human(payload))
        return 0
    except LookupError as exc:
        print(json.dumps({"error": "invalid_input", "message": str(exc)}), file=sys.stderr); return 2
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
