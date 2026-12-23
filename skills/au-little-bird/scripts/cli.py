#!/usr/bin/env python3
"""Read Little Bird Electronics Australia's public catalogue."""
import argparse
import json
import math
import re
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "littlebirdelectronics.com.au"
SITE = "https://" + HOST
PRODUCTS = SITE + "/public-api/v1/products"
HANDLE = re.compile(r"[a-z0-9][a-z0-9_-]{0,249}")
STOCK = "API availability can include supplier stock. Sydney stock and dispatch time unknown."


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def request(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True, parser_class=Parser)
    search = commands.add_parser("search", help="One page of product matches", allow_abbrev=False)
    search.add_argument("query", help="Keywords or part number")
    search.add_argument("--page", type=int, default=1)
    search.add_argument("--per-page", type=int, default=10, help="1–100 products (default 10)")
    product = commands.add_parser("product", help="All variants by product handle", allow_abbrev=False)
    product.add_argument("handle")
    for command in (search, product):
        command.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "product":
        if not HANDLE.fullmatch(args.handle):
            raise InputError("Use the product handle from search")
        return args, PRODUCTS + "/" + args.handle
    if not 1 <= args.page <= 1_000_000 or not 1 <= args.per_page <= 100:
        raise InputError("Use page 1–1000000 and per-page 1–100")
    if not args.query.strip() or len(args.query) > 160 or not args.query.isprintable():
        raise InputError("Enter 1–160 printable search characters")
    params = {"q": args.query.strip(), "page": args.page, "per_page": args.per_page}
    return args, PRODUCTS + "?" + urlencode(params)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def label(item, key):
    value = item[key]
    require(isinstance(value, str) and value.strip(), f"Invalid {key}")
    return value


def basic(item):
    handle = label(item, "handle")
    require(HANDLE.fullmatch(handle) and item["url"] == "/products/" + handle, "Invalid product URL")
    published = label(item, "published_at")
    require(datetime.fromisoformat(published.replace("Z", "+00:00")).tzinfo, "Missing publication zone")
    require(type(item["in_stock"]) is bool, "Invalid product stock")
    return {"handle": handle, "title": label(item, "title"), "url": SITE + item["url"],
            "published_at": published, "product_in_stock": item["in_stock"]}


def parse_search(data, args):
    page = data["meta"]
    rows = data["products"]
    keys = ("page", "per_page", "total_pages", "total")
    require(all(type(page[k]) is int and page[k] >= 0 for k in keys), "Invalid page metadata")
    n, size, pages, total = (page[k] for k in keys)
    require((n, size) == (args.page, args.per_page) and pages == (total + size - 1) // size,
            "Unexpected pagination")
    require(isinstance(rows, list) and len(rows) == max(0, min(size, total - (n - 1) * size)),
            "Incomplete search page")
    if not rows:
        raise InputError("No matching products" if not total else f"Page outside 1–{pages}")
    products = []
    for row in rows:
        item = basic(row)
        count = row["variant_count"]
        require(type(count) is int and count > 0, "Invalid variant count")
        products.append(dict(item, variant_count=count))
    require(len({p["handle"] for p in products}) == len(products), "Repeated product")
    return products, dict(page=n, per_page=size, total=total, total_pages=pages,
                          has_more=n < pages, complete=n == pages == 1)


def parse_product(data, handle):
    product = data["product"]
    item = basic(product)
    require(item["handle"] == handle, "Wrong product returned")
    variants = product["variants"]
    require(isinstance(variants, list) and variants, "No variants supplied")
    results = []
    for variant in variants:
        price = variant["price"]
        qty = variant["available_quantity"]
        require(variant["price_currency"] == "AUD" and type(price) in (float, int)
                and math.isfinite(price) and (price > 0 or (price == 0 and variant["in_stock"] is False)),
                "Invalid AUD price")
        require(type(qty) is int and qty >= 0 and type(variant["in_stock"]) is bool,
                "Invalid variant stock")
        results.append(dict(item, variant=label(variant, "title"), sku=label(variant, "sku"),
                            price_aud=price or None, in_stock=variant["in_stock"], available_quantity=qty))
    require(len({v["sku"] for v in results}) == len(results), "Duplicate variant SKU")
    return results, dict(total=len(results), has_more=False, complete=True, latest_data=item["published_at"])


def render(doc):
    meta = doc["meta"]
    print(f"{meta['publisher']} • {meta['retrieved_at']} • {meta['source_url']}")
    print(STOCK)
    if "page" in meta:
        print(f"Page {meta['page']}/{meta['total_pages']} • {meta['total']} products • use product for prices")
    else:
        print(f"{meta['total']} variants • AUD including GST")
    for row in doc["results"]:
        print(f"{row['title']} • {row['url']} • published {row['published_at']}")
        if "sku" in row:
            price = "Price unknown" if row["price_aud"] is None else f"AUD {row['price_aud']:.2f}"
            print(f"  {row['variant']} {row['sku']} {price} • "
                  f"in stock: {row['in_stock']} • available quantity: {row['available_quantity']}")
        else:
            print(f"  {row['handle']} • {row['variant_count']} variants • product in stock: {row['product_in_stock']}")


def main(argv):
    url = PRODUCTS
    args = None
    retry = None

    def metadata():
        return provenance(url, "Little Bird Electronics", licence="OpenAPI: MIT. Store content © Little Bird Electronics.")

    try:
        args, url = request(argv)
        data = nzfetch.fetch_json(url, timeout=10, allowed_hosts={HOST}, max_bytes=4_000_000)
        if args.command == "search":
            rows, info = parse_search(data, args)
        else:
            rows, info = parse_product(data, args.handle)
        doc = result_envelope(rows, dict(metadata(), **info, returned=len(rows), stock_note=STOCK,
                                         price_stock_as_of=None))
        code = 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        retry = exc.retry_after
        if isinstance(exc, nzfetch.Blocked):
            code, message = 4, f"network error: blocked: {exc}"
        elif exc.status == 404 and args.command == "product" and not exc.limited:
            code, message = 2, "Product handle not found (HTTP 404)"
        elif isinstance(exc, (nzfetch.UnexpectedReply, nzfetch.ResponseTooLarge)):
            code, message = 6, f"Invalid API response: {exc}"
        else:
            code, message = 5, f"network error: {exc}"
    except (ValueError, KeyError, TypeError, OverflowError) as exc:
        code, message = 6, f"Unexpected Little Bird response: {exc}"
    if code:
        doc = error_envelope(code, message, metadata(), retry_after=retry)
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif code:
        print(f"Error: {message} ({url})", file=sys.stderr)
    else:
        render(doc)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
