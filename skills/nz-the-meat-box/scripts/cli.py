#!/usr/bin/env python3
"""Read The Meat Box NZ store collections and individual pack labels."""
import argparse
import html
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://www.themeatbox.co.nz"
OWNER = "The Meat Box Ltd"
COLLECTIONS = ("beef", "chicken", "lamb", "pork", "seafood", "small-goods", "meat-specials", "meat-boxes")
FETCH = dict(allowed_hosts={"www.themeatbox.co.nz"}, timeout=12, max_bytes=4_000_000)
LIMIT = 250


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def webpage(url):
    data = nzfetch.fetch_text(url, **FETCH)
    if "</html>" not in data or "\ufffd" in data:
        raise ValueError("Incomplete storefront page")
    data = re.sub(r"<(script|style)\b[^>]*>.*?</\1>", "", data, flags=re.S | re.I)
    if f'property="og:url" content="{url}"' not in data:
        raise ValueError("Storefront returned a different page")
    return data


def product(item):
    tags = item.get("tags")
    if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
        raise ValueError("Missing or invalid visibility tags")
    if any("hidden" in t.lower() or t.lower() == "hide-boost" for t in tags):
        return None
    title = item.get("title")
    variants = item.get("variants")
    if not isinstance(title, str) or not title.strip() or "\ufffd" in title:
        raise ValueError("Invalid product name")
    if not isinstance(variants, list) or len(variants) != 1 or not isinstance(variants[0], dict):
        raise ValueError("Expected one variant per meat product")
    variant = variants[0]
    price = variant.get("price")
    available = variant.get("available")
    if (variant.get("title") != "Default Title" or type(available) is not bool
            or not isinstance(price, str) or not re.fullmatch(r"[0-9]+\.[0-9]{2}", price)
            or not price.strip("0.")):
        raise ValueError("Unexpected variant, price or availability")
    timestamp = variant.get("updated_at")
    try:
        updated = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        raise ValueError("Missing or invalid variant update time") from None
    now = datetime.now(timezone.utc)
    if updated.tzinfo is None or updated > now + timedelta(minutes=10):
        raise ValueError("Invalid variant time zone or future update")
    row = dict(name=title.strip(), handle=item["handle"], price_nzd=price,
               listed_available=available, updated_at=timestamp,
               url=ROOT + "/products/" + item["handle"])
    if updated < now - timedelta(days=1):
        row["warning"] = "Variant update older than 24 hours. Price and availability may be stale."
    return row


def collection(url):
    counts = re.findall(r'count-products-js">\s*<span>(\d+)</span>\s*Products', webpage(url))
    if len(counts) != 1 or not 1 <= int(counts[0]) <= 4 * LIMIT:
        raise ValueError("Missing, empty or unusually large product count")
    count = int(counts[0])
    rows = []
    seen = set()
    pages = (count + LIMIT - 1) // LIMIT
    for page in range(1, pages + 1):
        source = f"{url}/products.json?limit={LIMIT}&page={page}"
        payload = nzfetch.fetch_json(source, **FETCH)
        items = payload.get("products") if isinstance(payload, dict) else None
        if not isinstance(items, list) or len(items) != min(LIMIT, count - len(seen)):
            raise ValueError("Feed length disagrees with storefront count")
        for item in items:
            handle = item.get("handle") if isinstance(item, dict) else None
            if not isinstance(handle, str) or not re.fullmatch("[a-z0-9-]+", handle) or handle in seen:
                raise ValueError("Invalid or repeated product handle")
            seen.add(handle)
            row = product(item)
            if row:
                rows.append(row)
    if not rows:
        raise ValueError("No visible products in collection")
    return rows, count, pages


def pack(row):
    data = webpage(row["url"])
    heading = re.findall(r'<h1 class="product__title"[^>]*>(.*?)</h1>', data, re.S)
    if len(heading) != 1:
        raise ValueError("Missing or ambiguous product heading")
    name = re.findall(r'<span class="product__title-text">([^<]+)</span>', heading[0])
    sizes = re.findall(r'<span class="product__subtitle">([^<]*)</span>', heading[0])
    if len(name) != 1 or html.unescape(name[0]).strip() != row["name"] or len(sizes) > 1:
        raise ValueError("Changed product page or name")
    prices = re.findall(r'property="og:price:amount" content="([^"]+)"', data)
    stock = re.findall(r'<link itemprop="availability" href="https?://schema.org/([^"]+)"', data)
    expected = "InStock" if row["listed_available"] else "OutOfStock"
    if (prices != [row["price_nzd"]] or 'property="og:price:currency" content="NZD"' not in data
            or not stock or stock[0] != expected):
        raise ValueError("Store page and feed price or availability disagree")
    return dict(row, pack_label=(html.unescape(sizes[0]).strip() or None) if sizes else None)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("list", "product"):
        p = sub.add_parser(command, allow_abbrev=False)
        p.add_argument("collection", choices=COLLECTIONS)
        if command == "list":
            p.add_argument("--search", help="product name substring")
        else:
            p.add_argument("handle", help="exact product handle from list")
        p.add_argument("--json", action="store_true")
    url = ROOT + "/collections/all-meat"
    try:
        args = parser.parse_args(argv)
        url = ROOT + "/collections/" + args.collection
        if args.command == "list" and args.search is not None and not args.search.strip():
            raise InputError("Provide a non-empty product name")
        rows, count, pages = collection(url)
        visible = len(rows)
        if args.command == "product":
            rows = [r for r in rows if r["handle"] == args.handle]
            if not rows:
                raise InputError("Unknown product in this collection. Use list first.")
            url = rows[0]["url"]
            rows = [pack(rows[0])]
        elif args.search:
            rows = [r for r in rows if args.search.strip().casefold() in r["name"].casefold()]
            if not rows:
                raise InputError("No matching product in this collection")
        meta = provenance(url, OWNER)
        meta.update(collection=args.collection, collection_count=count, excluded=count-visible,
                    total=len(rows), pages=pages, paging_complete=True, currency="NZD", gst_inclusive=True)
        result = result_envelope(rows, meta)
    except InputError as exc:
        result = error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.Blocked as exc:
        result = error_envelope(4, f"Blocked: {exc}", provenance(url, OWNER),
                                retry_after=getattr(exc, "retry_after", None))
    except nzfetch.FetchError as exc:
        result = error_envelope(5, f"Network error: {exc}", provenance(url, OWNER))
    except ValueError as exc:
        result = error_envelope(6, str(exc), provenance(url, OWNER))

    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], url, file=sys.stderr)
    else:
        print(f"{len(rows)} matches from {count} products ({count-visible} excluded), {pages} pages complete")
        for row in rows:
            availability = "listed available" if row["listed_available"] else "listed unavailable"
            print(f"{row['name']} [{row['handle']}] — NZD {row['price_nzd']} incl GST — {availability}")
            if "pack_label" in row:
                print("Pack label:", row["pack_label"] or "unknown")
            print(row["url"], "updated", row["updated_at"])
            if "warning" in row:
                print(row["warning"])
        print(url, "retrieved", meta["retrieved_at"])
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
