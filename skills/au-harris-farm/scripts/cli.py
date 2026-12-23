#!/usr/bin/env python3
"""Read Harris Farm Markets' public search cards for one location."""
import argparse
import html
import json
import re
import sys
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlencode

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.harrisfarm.com.au"
ROOT = "https://" + HOST
SEARCH = ROOT + "/search"
TERMS = ROOT + "/pages/terms-conditions"
PAGE_SIZE = 50


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def parse_stores(doc):
    if not doc.rstrip().endswith("</html>"):
        raise ValueError("Incomplete search page")
    matrix = re.search(r'const storeMatrix\s*=\s*\[\s*\{([^{}]+)\}\s*,?\s*\]', doc)
    if not matrix:
        raise ValueError("Missing store matrix")
    stores = []
    for line in matrix[1].strip().splitlines():
        match = re.fullmatch(r'\s*(\d+):\s*"([^"]+)",?\s*', line)
        if not match or not match[2].strip():
            raise ValueError("Invalid store entry")
        stores.append({"id": match[1], "name": match[2]})
    if not stores or len({s["id"] for s in stores}) != len(stores):
        raise ValueError("Missing or repeated store IDs")
    return stores


def product(card, store_id):
    title = re.search(r'data-title="([^"]+)"\s+data-shopify-sku="([^"]+)"', card)
    link = re.search(r'href="(/products/[^"?\s]+)[^"]*" class="full-link"', card)
    prices = re.search(r"data-location-prices='([^']+)'", card)
    if not (title and link and prices):
        raise ValueError("Missing product name, SKU, link or location prices")
    mapping = json.loads(html.unescape(prices[1]), parse_float=Decimal, parse_int=Decimal)
    if not isinstance(mapping, dict) or not all(k.isdigit() for k in mapping):
        raise ValueError("Invalid location prices")
    price = mapping.get(store_id)
    if price is not None:
        if not isinstance(price, Decimal) or not re.fullmatch(r'\d+(?:\.\d{1,2})?', str(price)):
            raise ValueError("Invalid AUD price")
        price = f"{price:.2f}" if price > 0 else None
    available = re.search(r"data-available-locations='([^']+)'", card)
    marked = None
    if available:
        locations = json.loads(html.unescape(available[1]))
        if not isinstance(locations, list) or not all(isinstance(k, str) and k.isdigit() for k in locations):
            raise ValueError("Invalid availability list")
        marked = store_id in locations
    return {"name": html.unescape(title[1]), "sku": title[2], "url": ROOT + link[1],
            "price_aud": price, "listed_available": marked}


def parse_search(doc, query, page, location):
    stores = parse_stores(doc)
    matches = [s for s in stores if location.casefold() in (s["name"].casefold(), s["id"])]
    if len(matches) != 1:
        raise InvalidInput("Unknown or ambiguous store. Use stores for exact names and IDs.")
    title = re.search(r'<title>([^<]+)</title>', doc)
    if not title or 'Shopify.currency = {"active":"AUD"' not in doc:
        raise ValueError("Missing search title or AUD currency")
    heading = " ".join(html.unescape(title[1]).split())
    count = re.fullmatch(r'Search: ([\d,]+) results? found for "(.*)" – (?:Page (\d+) – )?Harris Farm Markets', heading)
    if not count or count[2].casefold() != query.casefold():
        raise ValueError("Unexpected search title or query")
    total = int(count[1].replace(",", ""))
    pages = (total + PAGE_SIZE - 1) // PAGE_SIZE
    if page > max(1, pages):
        raise InvalidInput(f"Page out of range ({pages} pages)")
    if int(count[3] or 1) != page:
        raise ValueError("Returned page differs from request")
    if total == 0:
        if "No results found" not in doc:
            raise ValueError("Unconfirmed empty search")
        raise InvalidInput("No products found for that query")
    grid = doc.partition('id="product-grid"')[2].partition('</ul>')
    cards = re.findall(r'<li\s+class="grid__item product-card product-item"(.*?)</li>', grid[0], re.S)
    expected = min(PAGE_SIZE, total - PAGE_SIZE * (page - 1))
    if not grid[1] or len(cards) != expected or grid[0].count("</li>") != expected:
        raise ValueError("Incomplete product grid or page size changed")
    rows = [product(card, matches[0]["id"]) for card in cards]
    if len({r["url"] for r in rows}) != expected:
        raise ValueError("Repeated product in results")
    info = {"store": matches[0], "total": total, "page": page, "pages": pages,
            "next_page": page + 1 if page < pages else None, "partial": pages > 1,
            "currency": "AUD", "scope": "Online location prices only. Stock and price dates unknown."}
    return rows, info


def request(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    stores = commands.add_parser("stores", help="List search location names and IDs")
    search = commands.add_parser("search", help="Search one page of groceries", allow_abbrev=False)
    search.add_argument("query")
    search.add_argument("--store", required=True, help="Exact name or ID from stores")
    search.add_argument("--page", type=int, default=1)
    for sub in (stores, search):
        sub.add_argument("--json", action="store_true")
    url = SEARCH

    def meta():
        return provenance(url, "Harris Farm Markets", licence="General information only. Reproduction prohibited. " + TERMS)

    try:
        args = parser.parse_args(argv)
        if args.command == "search":
            query = " ".join(args.query.split())
            if not query or len(query) > 100 or args.page < 1 or not args.store.strip():
                raise InvalidInput("Supply a product (1–100 characters), store and positive page")
            url += "?" + urlencode({"q": query, "type": "product", "page": args.page})
        doc = nzfetch.fetch_text(url, timeout=10, allowed_hosts={HOST}, max_bytes=5_000_000)
        if args.command == "stores":
            rows = parse_stores(doc)
            info = {"total": len(rows), "partial": False, "next_page": None}
        else:
            rows, info = parse_search(doc, query, args.page, args.store.strip())
        return result_envelope(rows, {**meta(), **info, "returned": len(rows), "data_date": None})
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.Blocked as exc:
        return error_envelope(4, f"network error: blocked: {exc}", meta(), retry_after=getattr(exc, "retry_after", None))
    except nzfetch.FetchError as exc:
        return error_envelope(5, f"network error: {exc}", meta())
    except ValueError as exc:
        return error_envelope(6, f"Search page format error: {exc}", meta())


def main(argv):
    data = request(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"{meta['source_url']} • retrieved {meta['retrieved_at']} • data date unknown")
        if "store" in meta:
            print(f"{meta['store']['name']} • {meta['scope']}")
            print(f"Page {meta['page']}/{meta['pages']} • {meta['returned']} of {meta['total']} search results")
            for row in data["results"]:
                flag = {True: "yes", False: "no", None: "unknown"}[row["listed_available"]]
                print(f"{row['name']} ({row['sku']}) • AUD {row['price_aud'] or 'unknown'} • listed available: {flag}")
                print(row["url"])
        else:
            print(f"{meta['total']} search locations")
            for row in data["results"]:
                print(row["id"], row["name"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
