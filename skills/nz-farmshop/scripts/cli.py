#!/usr/bin/env python3
"""Read FarmShop NZ collections and public variant prices."""
import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

SITE = "https://www.farmshop.co.nz"
HOSTS = ("www.farmshop.co.nz",)
OWNER = "FarmShop"
TERMS = "https://www.farmshop.co.nz/pages/terms-conditions"
NOTE = ("NZD per listed variant. FarmShop normally adds GST unless expressly included. "
        "Feed timestamps need not reflect price changes. Online availability is a listing flag only. Check the linked page for quote requirements, freight and stock.")


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def text(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("blank or missing text field")
    return " ".join(value.split())


def handle(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-z0-9-]+", value):
        raise ValueError("unexpected FarmShop handle")
    return value


def updated(row, *, live=False):
    stamp = datetime.fromisoformat(row["updated_at"].replace("Z", "+00:00"))
    if stamp.tzinfo is None or stamp > datetime.now(timezone.utc) + timedelta(minutes=5):
        raise ValueError("invalid or future update timestamp")
    if live and datetime.now(timezone.utc) - stamp > timedelta(days=2):
        raise ValueError("stale product feed timestamp (over two days old)")
    return stamp.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def page(url, key, size, index):
    data = nzfetch.fetch_json(f"{url}?limit={size}&page={index}", allowed_hosts=HOSTS, timeout=15)
    rows = data[key]
    if not isinstance(rows, list) or len(rows) > size:
        raise ValueError(f"unexpected {key} page")
    return rows


def collections():
    items = {}
    for index in range(1, 6):
        rows = page(SITE + "/collections.json", "collections", 250, index)
        for row in rows:
            key = handle(row["handle"])
            if key in items:
                raise ValueError("repeated collection across pages")
            items[key] = {"title": text(row["title"]), "handle": key, "updated_at": updated(row),
                          "url": SITE + "/collections/" + key}
        if len(rows) < 250:
            if not items:
                raise ValueError("empty collection index")
            return items
    raise ValueError("incomplete collection index after five pages")


def variant(product, item):
    key, variant_id = handle(product["handle"]), item["id"]
    if (type(variant_id) is not int or variant_id <= 0 or type(product["id"]) is not int
            or product["id"] != item["product_id"] or type(item["available"]) is not bool):
        raise ValueError("invalid product, variant or availability")
    sku = item["sku"]
    if sku is not None and not isinstance(sku, str):
        raise ValueError("unexpected SKU")
    price = item["price"]
    if not isinstance(price, str) or not re.fullmatch(r"[0-9]+\.[0-9]{2}", price):
        raise ValueError("unexpected NZD price")
    label = text(item["title"])
    return {"title": text(product["title"]), "variant": label if label != "Default Title" else None,
            "sku": (sku or "").strip() or None, "price_nzd": None if price == "0.00" else price,
            "available_online": item["available"], "updated_at": updated(item, live=True),
            "url": f"{SITE}/products/{key}?variant={variant_id}"}


def products(url):
    # The collection index count can include products absent from the storefront.
    html = nzfetch.fetch_text(url, allowed_hosts=HOSTS, timeout=15)
    counts = re.findall(r'<p id="ProductCount"[^>]*>\s*([0-9]+) Products?\s*</p>', html, re.I)
    if len(counts) != 1 or not 1 <= int(counts[0]) <= 500:
        raise ValueError("no products or missing or unsupported storefront count (expected 1 to 500)")
    total = int(counts[0])
    seen, variants, results = set(), set(), []
    for index in range(1, (total + 49) // 50 + 1):
        batch = page(url + "/products.json", "products", 50, index)
        if len(batch) != min(50, total - len(seen)):
            raise ValueError(f"incomplete or changed collection, expected {total} products across all pages")
        for product in batch:
            if product["id"] in seen or not isinstance(product["variants"], list) or not product["variants"]:
                raise ValueError("duplicate product or missing variants")
            seen.add(product["id"])
            if len(product["variants"]) >= 100:
                raise ValueError("variant list may be truncated")
            for item in product["variants"]:
                result = variant(product, item)
                if item["id"] in variants:
                    raise ValueError("duplicate variant")
                variants.add(item["id"])
                results.append(result)
    return results, total


def lookup(args, url):
    words = args.query.casefold().split() if args.query is not None else []
    if args.query is not None and not words:
        raise InvalidInput("provide search words")
    index = collections()
    info = {}
    if args.command == "collections":
        rows = list(index.values())
        keys = ("title", "handle")
    else:
        if args.collection not in index:
            raise InvalidInput("unknown collection handle, use collections to list handles")
        rows, total = products(url)
        keys = ("title", "variant", "sku")
        info.update(collection=args.collection, collection_products=total, note=NOTE, currency="NZD")
    matches = []
    for row in rows:
        haystack = " ".join(row[k] or "" for k in keys).casefold()
        if all(word in haystack for word in words):
            matches.append(row)
    if not matches:
        raise InvalidInput("no matching records in the selected catalogue scope")
    meta = provenance(url, OWNER, latest_data=max(r["updated_at"] for r in matches))
    meta.update(info, terms_url=TERMS, total=len(matches), before_filter=len(rows), complete=True)
    if args.command == "products":
        meta["unknown_prices"] = sum(row["price_nzd"] is None for row in matches)
        if meta["unknown_prices"]:
            meta["note"] += " Zero feed prices are shown as unknown. They do not mean free."
    return result_envelope(matches, meta)


def display(data):
    meta = data["meta"]
    print(f"{meta['total']} of {meta['before_filter']} records matching, all pages read")
    for row in data["results"]:
        if "handle" in row:
            print(f"{row['handle']} | {row['title']} | updated {row['updated_at']}")
        else:
            amount = "NZD " + row["price_nzd"] if row["price_nzd"] else "price unknown"
            print(f"{row['title']} | {row['variant'] or 'standard'} | SKU {row['sku'] or 'unknown'}")
            print(f"  {amount} | online flag {row['available_online']} | updated {row['updated_at']}\n  {row['url']}")
    if "note" in meta:
        print(meta["note"])
    print(f"{meta['source_url']} | retrieved {meta['retrieved_at']}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("collections", "products"):
        cmd = sub.add_parser(name, help="list collection handles" if name == "collections" else "list variants in one collection")
        if name == "products":
            cmd.add_argument("collection", help="exact handle from collections")
        cmd.add_argument("--query", help="require every word in the record")
        cmd.add_argument("--json", action="store_true", help="print JSON")
    url = SITE + "/collections.json"
    retry = None
    try:
        args = parser.parse_args(argv)
        if args.command == "products":
            if not re.fullmatch(r"[a-z0-9-]+", args.collection):
                raise InvalidInput("use a collection handle from collections")
            url = SITE + "/collections/" + args.collection
        data = lookup(args, url)
    except InvalidInput as exc:
        code, message = 2, str(exc)
    except nzfetch.Blocked as exc:
        code, message, retry = 4, f"network error: blocked: {exc}", getattr(exc, "retry_after", None)
    except nzfetch.UnexpectedReply:
        code, message = 6, "invalid FarmShop JSON"
    except nzfetch.FetchError as exc:
        code, message = 5, f"network error: {exc}"
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
        code, message = 6, f"FarmShop catalogue error: {exc}"
    else:
        if args.json:
            print(json.dumps(data, ensure_ascii=False))
        else:
            display(data)
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(url, OWNER), retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
