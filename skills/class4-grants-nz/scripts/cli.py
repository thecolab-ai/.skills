#!/usr/bin/env python3
"""Read-only CLI for NZ Class 4 gambling grants data.

Uses the Department of Internal Affairs / Granted.govt.nz public datasets
published on catalogue.data.govt.nz. Standard library only; no auth, no cache,
no browser automation, and no mutation.
"""
from __future__ import annotations

import argparse
import csv
import html
import io
import json
import pathlib
import re
import sys
import urllib.parse
from collections import defaultdict
from datetime import date, datetime, timezone
from typing import Any, Callable, Iterable

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "lib"))
import cli_args  # noqa: E402
import nzfetch  # noqa: E402

CKAN_BASE = "https://catalogue.data.govt.nz"
ALLOWED_HOSTS = ("catalogue.data.govt.nz", "www.dia.govt.nz", "www.granted.govt.nz")
REQUIRED_CSV_COLUMNS = (
    "Society_Name",
    "Final_Organisation_Name",
    "Status",
    "Year_of_Accept/Decline",
    "Category_1",
    "Category_2",
    "Territorial_Local_Authority",
    "Region",
)
CKAN_ACTION = CKAN_BASE + "/api/3/action/"
GRANTS_DATASET = "class-4-grants-data"
VENUES_DATASET = "class-4-gambling-venue-and-gaming-machine-numbers-quarterly-lists"
GRANTS_RESOURCE_ID = "06d99ad0-47d6-4591-84c7-8872a4f77da9"
GRANTS_CSV_URL = (
    CKAN_BASE
    + "/dataset/b6b7f1cc-bfa4-4c7a-81e8-8a03f2983cae/resource/"
    + GRANTS_RESOURCE_ID
    + "/download/class-4-grants-dataset-csv.csv"
)
GRANTED_URL = "https://www.granted.govt.nz/"
DIA_GRANTS_URL = "https://www.dia.govt.nz/Gambling-statistics-class-4-grants-data"
DIA_SOCIETIES_URL = "https://www.dia.govt.nz/Services-Casino-and-Non-Casino-Gaming-List-of-Society-Websites"
UA = "class4-grants-nz-skill/1.0 (+https://github.com/thecolab-ai/.skills)"

# DIA renamed the amount columns in 2026. Output keeps the earlier names, so each
# maps to the header names the CSV has used, checked in order.
AMOUNT_COLUMNS = {
    "Amount_Requested_Final": ("Amount_Requested_Final", "Amount_Requested"),
    "Amount_Granted_Final": ("Amount_Granted_Final", "Amount_Granted"),
    "Amount_Refunded_Clean": ("Amount_Refunded_Clean", "Amount_Refunded"),
}
FIELD_ALIASES = {
    "society": "Society_Name",
    "funder": "Society_Name",
    "organisation": "Final_Organisation_Name",
    "organization": "Final_Organisation_Name",
    "recipient": "Final_Organisation_Name",
    "status": "Status",
    "year": "Year_of_Accept/Decline",
    "category1": "Category_1",
    "category2": "Category_2",
    "tla": "Territorial_Local_Authority",
    "region": "Region",
}


def die(message: str, code: int = 1, retry_after: str | None = None) -> None:
    retry_after = nzfetch.wait_with(code, retry_after)
    if retry_after and "(retry after:" not in message:
        message += f" (retry after: {retry_after})"
    if retry_after and "--json" in sys.argv:
        kind = {4: "blocked", 6: "source_schema_changed"}.get(code, "source_unavailable")
        print(json.dumps({"error": kind, "retry_after": retry_after, "message": message}, ensure_ascii=False), file=sys.stderr)
    else:
        print(f"class4-grants-nz: {message}", file=sys.stderr)
    raise SystemExit(code)


def fetch_json(url: str, timeout: int = 30) -> dict[str, Any]:
    try:
        return nzfetch.fetch_json(url, timeout=timeout, accept="*/*", allowed_hosts=ALLOWED_HOSTS)
    except nzfetch.Blocked as e:
        die(f"network error calling {url}: {nzfetch.error_text(e)}", code=4, retry_after=e.retry_after)
    except nzfetch.FetchError as e:
        die(f"network error calling {url}: {nzfetch.error_text(e)}", code=5, retry_after=e.retry_after)


def fetch_text(url: str, timeout: int = 30) -> str:
    try:
        return nzfetch.fetch_text(url, timeout=timeout, allowed_hosts=ALLOWED_HOSTS)
    except nzfetch.Blocked as e:
        die(f"network error calling {url}: {nzfetch.error_text(e)}", code=4, retry_after=e.retry_after)
    except nzfetch.FetchError as e:
        die(f"network error calling {url}: {nzfetch.error_text(e)}", code=5, retry_after=e.retry_after)


def ckan(action: str, params: dict[str, Any]) -> dict[str, Any]:
    query = urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
    url = CKAN_ACTION + action + ("?" + query if query else "")
    data = fetch_json(url)
    if not isinstance(data, dict):
        die(f"unexpected CKAN {action} response schema: expected JSON object", code=6)
    if not data.get("success"):
        die(f"CKAN {action} returned success=false: {data.get('error')}", code=6)
    result = data.get("result")
    if not isinstance(result, dict):
        die(f"unexpected CKAN {action} result schema", code=6)
    return {"source_url": url, "result": result}


def emit(payload: dict[str, Any], json_flag: bool, renderer: Callable[[dict[str, Any]], None]) -> None:
    if json_flag:
        print(json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True))
    else:
        renderer(payload)


def norm(text: Any) -> str:
    return re.sub(r"\s+", " ", str(text or "").strip()).lower()


# The source leaves some amounts empty and writes NULL in 2,271 refund cells:
# both mean "not stated". Any other text that is not a plain number is unreadable.
BLANK_AMOUNTS = {"", "null"}
# Commas count only as thousands separators: "1,2,3" and "1 2" are not amounts.
AMOUNT_TEXT = re.compile(r"(-?)(?:\$ ?)?(-?)([1-9][0-9]{0,2}(?:,[0-9]{3})+(?:\.[0-9]*)?|[0-9]+(?:\.[0-9]*)?|\.[0-9]+)")
MAX_AMOUNT = 1e12  # Far above any grant; larger text is a data error, or infinity.


def money(value: Any) -> float | None:
    """Return a source amount, or None when it is blank or unreadable: never a guessed $0."""
    match = AMOUNT_TEXT.fullmatch(str(value or "").strip())
    if not match or (match[1] and match[2]):
        return None
    amount = float(match[3].replace(",", ""))
    if amount > MAX_AMOUNT:
        return None
    return -amount if amount and (match[1] or match[2]) else amount


def amount_is_blank(value: Any) -> bool:
    return re.sub(r"[$,\s]", "", str(value or "")).lower() in BLANK_AMOUNTS


def add_amount(total: float | None, value: Any) -> float | None:
    """Add a readable amount to a running total; blank and unreadable ones add nothing."""
    amount = money(value)
    if amount is None:
        return total
    return amount if total is None else total + amount


def total_out(total: float | None, rows: int) -> float | None:
    """Round a total; None when the rows it covers held no readable amount."""
    if total is None:
        return None if rows else 0.0
    return round(total, 2)


def fmt_money(value: float | None) -> str:
    return "unknown" if value is None else f"${value:,.2f}"


def clean_row(row: dict[str, str]) -> dict[str, Any]:
    out: dict[str, Any] = dict(row)
    for field in AMOUNT_COLUMNS:
        out[field + "_Number"] = money(row.get(field))
    return out


def amount_columns(fieldnames: Iterable[str]) -> dict[str, str]:
    """Map each output amount name to its CSV column, or fail: a missing one is not $0."""
    present = set(fieldnames)
    found = {
        name: next((header for header in headers if header in present), None)
        for name, headers in AMOUNT_COLUMNS.items()
    }
    missing = [" or ".join(AMOUNT_COLUMNS[name]) for name, header in found.items() if header is None]
    if missing:
        die(f"unexpected grants CSV schema: missing amount column(s): {'; '.join(missing)}", code=6)
    return {name: header for name, header in found.items() if header}


def unreadable_amounts(row: dict[str, str]) -> int:
    """Count amounts that are neither blank nor a number money() can read."""
    return sum(
        money(row.get(name)) is None and not amount_is_blank(row.get(name))
        for name in AMOUNT_COLUMNS
    )


def decision_date(row: dict[str, str]) -> str:
    """Return the accept/decline date as YYYY-MM-DD, or '' when absent, invalid or in the future."""
    text = str(row.get("Date_of_Accept/Decline") or "").strip()
    match = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})\b", text)
    parts = (match[3], match[2], match[1]) if match else text[:10].split("-")
    try:
        value = date(*map(int, parts))
    except (TypeError, ValueError):
        return ""
    return value.isoformat() if value <= date.today() else ""


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def csv_rows(timeout: int = 90) -> Iterable[dict[str, str]]:
    try:
        body, content_type, _final = nzfetch.fetch_bytes(
            GRANTS_CSV_URL,
            timeout=timeout,
            accept="text/csv,application/octet-stream,*/*",
            expect_json=False,
            allowed_hosts=ALLOWED_HOSTS,
        )
    except nzfetch.Blocked as e:
        die(f"network error downloading grants CSV: {nzfetch.error_text(e)}", code=4, retry_after=e.retry_after)
    except nzfetch.FetchError as e:
        die(f"network error downloading grants CSV: {nzfetch.error_text(e)}", code=5, retry_after=e.retry_after)
    text = body.decode("utf-8-sig", errors="replace")
    head = text.lstrip()[:512].lower()
    if "html" in (content_type or "").lower() or head.startswith("<!doctype html") or head.startswith("<html") or "incapsula" in head:
        die(f"network error downloading grants CSV: blocked HTML response from {GRANTS_CSV_URL}", code=4)
    try:
        reader = csv.DictReader(io.StringIO(text, newline=""), strict=True)
        fieldnames = [name.strip() for name in reader.fieldnames or ()]
        reader.fieldnames = fieldnames
        missing = [col for col in REQUIRED_CSV_COLUMNS if col not in fieldnames]
        if missing:
            die(f"unexpected grants CSV schema: missing required column(s): {', '.join(missing)}", code=6)
        amounts = amount_columns(fieldnames)
        if not text.endswith("\n"):
            die("unexpected grants CSV schema: the file stops part-way through a line, so part of it is missing", code=6)
        empty = True
        for row in reader:
            empty = False
            # A cell that is missing, not just empty, means the file was cut off: its amounts are unknown, not zero.
            if None in row or None in row.values():
                die(f"unexpected grants CSV schema: line {reader.line_num} is incomplete, so part of the file is missing", code=6)
            yield {**row, **{name: row[header] for name, header in amounts.items()}}
        if empty:
            die("unexpected grants CSV schema: header but no rows", code=6)
    except csv.Error as e:
        die(f"invalid grants CSV: {e}", code=6)


def matches(row: dict[str, str], args: argparse.Namespace) -> bool:
    if args.year and str(row.get("Year_of_Accept/Decline", "")).strip() != str(args.year):
        return False
    if args.status and norm(row.get("Status")) != norm(args.status):
        return False
    if args.society and norm(args.society) not in norm(row.get("Society_Name")):
        return False
    if args.recipient:
        recipient_name = str(row.get("Final_Organisation_Name") or "").strip() or str(row.get("Organisation_Name") or "").strip()
        if norm(args.recipient) not in norm(recipient_name):
            return False
    if args.category and norm(args.category) not in (norm(row.get("Category_1")) + " " + norm(row.get("Category_2"))):
        return False
    if args.region and norm(args.region) not in norm(row.get("Region")):
        return False
    if args.tla and norm(args.tla) not in norm(row.get("Territorial_Local_Authority")):
        return False
    if args.query:
        haystack = " ".join(str(v) for v in row.values())
        if norm(args.query) not in norm(haystack):
            return False
    return True


def dataset_summary(pkg: dict[str, Any]) -> dict[str, Any]:
    org = pkg.get("organization") or {}
    return {
        "name": pkg.get("name"),
        "title": pkg.get("title"),
        "organisation": org.get("title") or org.get("name") if isinstance(org, dict) else None,
        "notes": pkg.get("notes"),
        "metadata_modified": pkg.get("metadata_modified"),
        "url": f"{CKAN_BASE}/dataset/{pkg.get('name')}",
        "resources": [
            {
                "id": r.get("id"),
                "name": r.get("name"),
                "format": r.get("format"),
                "url": r.get("url"),
                "last_modified": r.get("last_modified") or r.get("created"),
                "datastore_active": r.get("datastore_active"),
            }
            for r in pkg.get("resources", [])
        ],
    }


def cmd_datasets(args: argparse.Namespace) -> None:
    ids = [GRANTS_DATASET, VENUES_DATASET]
    packages = []
    source_urls = []
    for package_id in ids:
        data = ckan("package_show", {"id": package_id})
        source_urls.append(data["source_url"])
        packages.append(dataset_summary(data["result"]))
    payload = {
        "kind": "datasets",
        "source": "data.govt.nz CKAN / DIA / Granted.govt.nz",
        "source_urls": source_urls,
        "granted_url": GRANTED_URL,
        "dia_grants_url": DIA_GRANTS_URL,
        "datasets": packages,
    }
    emit(payload, args.json, render_datasets)


def render_datasets(payload: dict[str, Any]) -> None:
    print("Class 4 grants / Granted.govt.nz public datasets")
    print(f"Granted portal: {payload['granted_url']}")
    for ds in payload["datasets"]:
        print(f"\n- {ds['title']} ({ds['name']})")
        print(f"  organisation: {ds.get('organisation') or '-'} | modified: {(ds.get('metadata_modified') or '')[:10]}")
        print(f"  url: {ds['url']}")
        for r in ds["resources"][:6]:
            print(f"  * {r.get('name') or r.get('id')} [{r.get('format') or '-'}] {r.get('url')}")


def cmd_preview(args: argparse.Namespace) -> None:
    rows = []
    retrieved_at = utc_now()
    # Every row is read, even for a few, because that is what shows the file is whole.
    for row in csv_rows():
        if len(rows) < args.limit:
            rows.append(clean_row(row))
    payload = {"kind": "preview", "source_url": GRANTS_CSV_URL, "retrieved_at": retrieved_at, "count": len(rows), "records": rows}
    emit(payload, args.json, render_records)


def cmd_grants(args: argparse.Namespace) -> None:
    records = []
    scanned = 0
    matched = 0
    unreadable = 0
    latest = ""
    retrieved_at = utc_now()
    total_granted: float | None = None
    total_requested: float | None = None
    for row in csv_rows():
        scanned += 1
        latest = max(latest, decision_date(row))
        if not matches(row, args):
            continue
        matched += 1
        unreadable += unreadable_amounts(row)
        total_granted = add_amount(total_granted, row.get("Amount_Granted_Final"))
        total_requested = add_amount(total_requested, row.get("Amount_Requested_Final"))
        if len(records) < args.limit:
            records.append(clean_row(row))
    warn_unreadable(unreadable)
    payload = {
        "kind": "grants",
        "source_url": GRANTS_CSV_URL,
        "retrieved_at": retrieved_at,
        "latest_data": latest or None,
        "unreadable_amounts": unreadable,
        "filters": filter_payload(args),
        "scanned": scanned,
        "matched": matched,
        "returned": len(records),
        "total_requested": total_out(total_requested, matched),
        "total_granted": total_out(total_granted, matched),
        "records": records,
    }
    emit(payload, args.json, render_records)


def warn_unreadable(count: int) -> None:
    if count:
        print(f"class4-grants-nz: warning: {count} amounts could not be read and are left out of the totals", file=sys.stderr)


def filter_payload(args: argparse.Namespace) -> dict[str, Any]:
    return {k: getattr(args, k, None) for k in ["query", "year", "status", "society", "recipient", "category", "region", "tla"] if getattr(args, k, None)}


def render_records(payload: dict[str, Any]) -> None:
    if payload["kind"] == "grants":
        print(
            f"Class 4 grants: {payload['matched']:,} matched from {payload['scanned']:,} rows; "
            f"granted {fmt_money(payload['total_granted'])}"
        )
        print(f"Latest decision in the source: {payload['latest_data'] or 'unknown'} | source: {payload['source_url']}")
    else:
        print(f"Class 4 grants preview: {payload['count']} rows")
    for row in payload.get("records", []):
        recipient = str(row.get("Final_Organisation_Name") or "").strip() or str(row.get("Organisation_Name") or "").strip()
        print(
            "- "
            + f"{row.get('Year_of_Accept/Decline')} | {row.get('Status')} | {row.get('Society_Name')} -> "
            + f"{recipient} | "
            + f"granted {row.get('Amount_Granted_Final')} | {row.get('Category_1')} / {row.get('Category_2')} | "
            + f"{row.get('Territorial_Local_Authority')}, {row.get('Region')}"
        )


def cmd_funders(args: argparse.Namespace) -> None:
    aggregate(args, key_field="Society_Name", kind="funders")


def cmd_recipients(args: argparse.Namespace) -> None:
    aggregate(args, key_field="Final_Organisation_Name", kind="recipients", fallback_field="Organisation_Name")


def cmd_categories(args: argparse.Namespace) -> None:
    aggregate(args, key_field=args.field, kind="categories")


def aggregate(args: argparse.Namespace, key_field: str, kind: str, *, fallback_field: str | None = None) -> None:
    buckets: dict[str, dict[str, Any]] = defaultdict(lambda: {"applications": 0, "accepted": 0, "declined": 0, "requested": None, "granted": None, "refunded": None})
    scanned = 0
    unreadable = 0
    latest = ""
    retrieved_at = utc_now()
    for row in csv_rows():
        scanned += 1
        latest = max(latest, decision_date(row))
        if not matches(row, args):
            continue
        primary = str(row.get(key_field) or "").strip()
        fallback = str(row.get(fallback_field) or "").strip() if fallback_field else ""
        key = primary or fallback or "Unknown"
        bucket = buckets[key]
        bucket["applications"] += 1
        unreadable += unreadable_amounts(row)
        status = norm(row.get("Status"))
        if status == "accepted":
            bucket["accepted"] += 1
        elif status == "declined":
            bucket["declined"] += 1
        for total, column in (("requested", "Amount_Requested_Final"), ("granted", "Amount_Granted_Final"), ("refunded", "Amount_Refunded_Clean")):
            bucket[total] = add_amount(bucket[total], row.get(column))
    rows = []
    for name, b in buckets.items():
        rows.append({"name": name, **{k: round(v, 2) if isinstance(v, float) else v for k, v in b.items()}})
    sort_key = args.sort
    rows.sort(key=lambda r: (r.get(sort_key) or 0, r.get("name") or ""), reverse=sort_key != "name")
    rows = rows[: args.limit]
    warn_unreadable(unreadable)
    payload = {"kind": kind, "source_url": GRANTS_CSV_URL, "retrieved_at": retrieved_at, "latest_data": latest or None, "unreadable_amounts": unreadable, "group_by": key_field, "filters": filter_payload(args), "scanned": scanned, "count": len(rows), "records": rows}
    emit(payload, args.json, render_aggregate)


def render_aggregate(payload: dict[str, Any]) -> None:
    print(f"Class 4 grant {payload['kind']} grouped by {payload['group_by']} ({payload['count']} shown)")
    print(f"Latest decision in the source: {payload['latest_data'] or 'unknown'} | source: {payload['source_url']}")
    for row in payload["records"]:
        print(
            f"- {row['name']}: {row['applications']:,} applications, {row['accepted']:,} accepted, "
            f"granted {fmt_money(row['granted'])}, requested {fmt_money(row['requested'])}"
        )


def cmd_society_websites(args: argparse.Namespace) -> None:
    page_html = fetch_text(DIA_SOCIETIES_URL)
    links = []
    for raw_href, label in re.findall(r'<a\s+[^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', page_html, flags=re.I | re.S):
        href = html.unescape(raw_href).strip()
        text = re.sub(r"<[^>]+>", " ", label)
        text = re.sub(r"\s+", " ", html.unescape(text)).strip()
        if not text or not href:
            continue
        if "societ" in text.lower() or "trust" in text.lower() or "foundation" in text.lower() or "gaming" in text.lower() or "charity" in text.lower():
            links.append({"name": text, "url": urllib.parse.urljoin(DIA_SOCIETIES_URL, href)})
    # De-duplicate while preserving order.
    seen = set()
    unique = []
    for item in links:
        key = (item["name"].lower(), item["url"])
        if key not in seen:
            seen.add(key)
            unique.append(item)
    if not unique:
        die(f"unexpected DIA society-websites page markup at {DIA_SOCIETIES_URL}: no society links found", code=6)
    payload = {"kind": "society-websites", "source_url": DIA_SOCIETIES_URL, "count": len(unique[: args.limit]), "records": unique[: args.limit]}
    emit(payload, args.json, render_society_websites)


def render_society_websites(payload: dict[str, Any]) -> None:
    print(f"DIA society website links ({payload['count']} shown)")
    for item in payload["records"]:
        print(f"- {item['name']}: {item['url']}")


def add_filter_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--query", help="case-insensitive text search across grant row fields")
    parser.add_argument("--year", type=int, help="accept/decline year, e.g. 2024")
    parser.add_argument("--status", choices=["Accepted", "Declined"], help="grant application status")
    parser.add_argument("--society", help="society/funder name contains")
    parser.add_argument("--recipient", help="recipient/final organisation name contains")
    parser.add_argument("--category", help="category 1 or 2 contains")
    parser.add_argument("--region", help="region contains")
    parser.add_argument("--tla", help="territorial local authority contains")


def main() -> None:
    parser = argparse.ArgumentParser(description="Query NZ Class 4 grants / Granted.govt.nz public data")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("datasets", help="show grants and gaming-machine datasets from data.govt.nz")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_datasets)

    p = sub.add_parser("preview", help="download and show the first rows of the Class 4 grants CSV")
    p.add_argument("--limit", type=int, default=5)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_preview)

    p = sub.add_parser("grants", help="filter grant application rows")
    add_filter_args(p)
    p.add_argument("--limit", type=int, default=20)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_grants)

    for name, help_text, func in [
        ("funders", "aggregate grants by society/funder", cmd_funders),
        ("recipients", "aggregate grants by recipient organisation", cmd_recipients),
    ]:
        p = sub.add_parser(name, help=help_text)
        add_filter_args(p)
        p.add_argument("--limit", type=int, default=20)
        p.add_argument("--sort", choices=["name", "applications", "accepted", "declined", "requested", "granted", "refunded"], default="granted")
        p.add_argument("--json", action="store_true")
        p.set_defaults(func=func)

    p = sub.add_parser("categories", help="aggregate grants by Category_1 or Category_2")
    add_filter_args(p)
    p.add_argument("--field", choices=["Category_1", "Category_2"], default="Category_1")
    p.add_argument("--limit", type=int, default=20)
    p.add_argument("--sort", choices=["name", "applications", "accepted", "declined", "requested", "granted", "refunded"], default="granted")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_categories)

    p = sub.add_parser("society-websites", help="extract DIA list of Class 4 society website links")
    p.add_argument("--limit", type=int, default=50)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_society_websites)

    args = cli_args.parse(parser)
    if hasattr(args, "limit") and args.limit < 1:
        die("--limit must be >= 1")
    args.func(args)


if __name__ == "__main__":
    main()
