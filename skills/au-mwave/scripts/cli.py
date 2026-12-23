#!/usr/bin/env python3
"""Read Mwave Australia's public search suggestions and product pages."""
import argparse
import html
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.mwave.com.au"
SITE = "https://" + HOST
HANDLE = re.compile(r"[a-z0-9][a-z0-9_-]{0,249}")
SEARCH_NOTE = "Predictive suggestions only. Total matches and further results unknown."
PRODUCT_NOTE = "Dispatch estimate only. No delivery date or stock refresh timestamp."


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def request(argv):
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    search = sub.add_parser("search", help="Predictive product suggestions", allow_abbrev=False)
    search.add_argument("query", help="Product keywords or SKU")
    search.add_argument("--limit", type=int, default=5, choices=range(1, 11))
    product = sub.add_parser("product", help="Check one product page", allow_abbrev=False)
    product.add_argument("handle", help="Handle returned by search")
    for command in (search, product):
        command.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "product":
        if not HANDLE.fullmatch(args.handle):
            raise InputError("Use the product handle from search")
        return args, SITE + "/products/" + args.handle
    if not args.query.strip() or len(args.query) > 160 or not args.query.isprintable():
        raise InputError("Enter 1–160 printable search characters")
    params = {"q": args.query.strip(), "resources[type]": "product", "resources[limit]": args.limit,
              "resources[options][fields]": "title,vendor,variants.sku,body,tag"}
    return args, SITE + "/search/suggest.json?" + urlencode(params)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def label(item, key):
    value = item[key]
    require(isinstance(value, str) and value.strip(), f"Invalid {key}")
    return value


def suggestions(data, limit):
    products = data["resources"]["results"]["products"]
    require(isinstance(products, list) and len(products) <= limit, "Unexpected suggestion list")
    if not products:
        raise InputError("No suggestions. Try different product keywords or a store SKU.")
    rows = []
    for product in products:
        handle = label(product, "handle")
        require(HANDLE.fullmatch(handle), "Invalid handle")
        path = "/products/" + handle
        require(label(product, "url").split("?")[0] == path, "Unexpected product URL")
        rows.append(dict(title=label(product, "title"), handle=handle, url=SITE + path))
    require(len({p["handle"] for p in rows}) == len(rows), "Repeated suggestions")
    return rows, dict(total=None, complete=False, limit=limit, note=SEARCH_NOTE, latest_data=None)


def stock_panel(text):
    blocks = re.findall(r'<div id="[^"]*__click_collect_dispatch_estimate_[^"]*"[^>]*>(.*?)</div>', text, re.S)
    values = set()
    for block in blocks:
        lines = re.findall(r'<p\b[^>]*>(.*?)</p>', block, re.S)
        values.add(tuple(" ".join(html.unescape(re.sub("<[^>]+>", "", line)).split()) for line in lines))
    if len(values) == 1:
        lines = values.pop()
        if len(lines) == 2 and all(lines) and lines[0].lower() in ("in stock at mwave", "available at supplier"):
            return lines
    return None, None


def detail(text, url):
    scripts = re.findall(r'<script type="application/ld\+json">(.*?)</script>', text, re.S)
    records = [json.loads(script) for script in scripts]
    matches = [p for p in records if isinstance(p, dict) and p.get("@type") == "Product"]
    require(len(matches) == 1 and matches[0]["url"] == url, "Expected one matching product")
    product = matches[0]
    offer = product["offers"]
    require(isinstance(offer, dict) and offer["@type"] == "Offer", "Expected one offer")
    price = label(offer, "price")
    require(offer["priceCurrency"] == "AUD" and re.fullmatch(r"[0-9]{1,8}\.[0-9]{2}", price)
            and int(price.replace(".", "")) > 0, "Invalid AUD price")
    sku = label(product, "sku")
    displayed = re.findall(r'<span class="sku-bar__sku">\s*SKU ([^<]+)</span>', text)
    require({html.unescape(s).strip() for s in displayed} == {sku}, "Missing or inconsistent displayed SKU")
    models = re.findall(r'<span class="sku-bar__model">\s*Model# ([^<]+)</span>', text)
    models = {html.unescape(m).strip() for m in models if m.strip()}
    published = None
    match = re.search(r'window\.SwymProductInfo\.product\s*=\s*', text)
    if match:
        listing, _ = json.JSONDecoder().raw_decode(text, match.end())
        require(SITE + "/products/" + listing["handle"] == url, "Mismatched listing")
        published = label(listing, "published_at")
        require(datetime.fromisoformat(published.replace("Z", "+00:00")).tzinfo, "Unknown date zone")
    stock, dispatch = stock_panel(text)
    row = dict(title=label(product, "name"), url=url, sku=sku, model=models.pop() if len(models) == 1 else None,
               price_aud=price, stock_message=stock, dispatch=dispatch, published_at=published)
    note = PRODUCT_NOTE if stock else "Stock and dispatch unknown. Missing or unrecognised dispatch panel."
    return [row], dict(total=1, complete=bool(stock), note=note, latest_data=published)


def render(doc):
    meta = doc["meta"]
    print(f"Mwave Australia • {meta['retrieved_at']} • {meta['source_url']}")
    print(f"{meta['returned']} returned • {meta['note']}")
    for row in doc["results"]:
        print(f"{row['title']} • {row['url']}")
        if "sku" in row:
            print(f"  SKU {row['sku']} • model {row['model'] or 'unknown'} • AUD {row['price_aud']}")
            if row["stock_message"]:
                print(f"  {row['stock_message']} • {row['dispatch']}")
            print(f"  Published {row['published_at'] or 'unknown'}")
        else:
            print(f"  {row['handle']}")


def main(argv):
    url = SITE
    retry = None

    def metadata():
        return provenance(url, "Mwave Australia", licence="© Mwave Australia. All rights reserved.")

    try:
        args, url = request(argv)
        options = dict(timeout=10, allowed_hosts={HOST}, max_bytes=6_000_000)
        if args.command == "search":
            rows, info = suggestions(nzfetch.fetch_json(url, **options), args.limit)
        else:
            rows, info = detail(nzfetch.fetch_text(url, **options), url)
        doc = result_envelope(rows, dict(metadata(), **info, returned=len(rows), price_stock_as_of=None))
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
            code, message = 6, f"Invalid reply: {exc}"
        else:
            code, message = 5, f"network error: {exc}"
    except (ValueError, KeyError, TypeError, RecursionError) as exc:
        code, message = 6, f"Unexpected Mwave response: {exc}"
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
