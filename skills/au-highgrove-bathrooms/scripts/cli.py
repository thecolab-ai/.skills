#!/usr/bin/env python3
"""Find Highgrove Bathrooms Australia products and read prices and specifications."""
import argparse
import html
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlencode

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "www.highgrovebathrooms.com.au"
SITE = "https://" + HOST
HANDLE = re.compile(r"[a-z0-9][a-z0-9_-]{0,249}")
SEARCH_NOTE = "Predictive suggestions only. Total matches and further results unknown."
PRODUCT_NOTE = "AUD including GST where applicable. No stock, delivery or update date. Units unknown where omitted."


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def request(argv):
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    search = sub.add_parser("search", help="Predictive product suggestions", allow_abbrev=False)
    search.add_argument("query", help="Product name or code")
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
              "resources[options][fields]": "title,variants.sku"}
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
    require(not data.get("error") and not data.get("errors"), "The search reports an error")
    require(products or data == {"resources": {"results": {"products": []}}}, "The empty suggestion list came with something else")
    rows = []
    for product in products:
        handle = label(product, "handle")
        require(HANDLE.fullmatch(handle), "Invalid handle")
        path = "/products/" + handle
        require(label(product, "url").split("?")[0] == path, "Unexpected product URL")
        rows.append(dict(title=label(product, "title"), handle=handle, url=SITE + path))
    require(len({p["handle"] for p in rows}) == len(rows), "Repeated suggestions")
    note = SEARCH_NOTE + (" No suggestions listed for these keywords." if not rows else "")
    return rows, dict(total=None, complete=False, limit=limit, note=note, latest_data=None)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def single(pattern, markup):
    matches = re.findall(pattern, markup, re.S)
    require(len(matches) == 1, "Missing or ambiguous product field")
    return matches[0]


def specifications(main):
    body = single(r'<table class="product-tab-specs__table">\s*<tbody>(.*?)</tbody>\s*</table>', main)
    cells = re.findall(r'<tr>\s*<th>([^<]+)</th>\s*<td>(.*?)</td>\s*</tr>', body, re.S)
    require(len(cells) == body.count("<tr") == body.count("<th") == body.count("<td")
            == body.count("</tr>") == body.count("</th>") == body.count("</td>"),
            "Incomplete specifications")
    specs = {}
    for raw_key, value in cells:
        key = clean(raw_key)
        require(key and key not in specs and not re.search(r"<(?:script|img|style)\b", value, re.I),
                "Ambiguous specification")
        specs[key] = clean(value) or None
    require("PRODUCT CODE" in specs and len(specs) > 1, "Missing specifications")
    return specs


def product(page, url):
    require(page.rstrip().endswith("</html>") and "\ufffd" not in page, "Truncated listing")
    require(single(r'<link\s+rel="canonical"\s+href="([^"]+)"\s*>', page) == url,
            "Redirected product")
    main = single(r'<main\b[^>]*>(.*?)</main>', page)
    title = clean(single(r"<h1\b[^>]*>(.*?)</h1>", main))
    sku = clean(single(r'<span class="sku_wrapper">([^<]+)</span>', main))
    specs = specifications(main)
    require(title and sku and sku == specs["PRODUCT CODE"], "Inconsistent product code")
    prices = clean(single(r"<product-price\b[^>]*>(.*?)</product-price>", main))
    money = r"\$(?:[0-9]+|[1-9][0-9]{0,2}(?:,[0-9]{3})+)\.[0-9]{2}"
    match = re.fullmatch(rf"({money})|Sale price ({money}) Regular price ({money})(?: Save {money})?", prices)
    require(match, "Unrecognised display price")
    price = (match[1] or match[2])[1:].replace(",", "")
    regular = match[3][1:].replace(",", "") if match[3] else None
    records = [empty_page.no_error(json.loads(raw)) for raw in re.findall(
        r'<script type="application/ld\+json">(.*?)</script>', page, re.S)]
    item, = [r for r in records if isinstance(r, dict) and r.get("@type") == "Product"]
    offer = item["offers"]
    require(item["url"] == url and item["sku"] == sku and " ".join(item["name"].split()) == title,
            "Product identity mismatch")
    require(offer["@type"] == "Offer" and offer["priceCurrency"] == "AUD" and offer["price"] == price
            and int(price.replace(".", "")) > 0 and offer["url"].split("?")[0] == url,
            "Unverified AUD price")
    row = dict(title=title, sku=sku, price_aud=price, regular_price_aud=regular, specifications=specs, url=url)
    return [row], dict(total=1, complete=all(specs.values()), latest_data=None, note=PRODUCT_NOTE)


def render(doc):
    meta = doc["meta"]
    print(f"Highgrove Bathrooms • {meta['retrieved_at']} • {meta['source_url']}")
    print(f"{meta['returned']} returned • {meta['note']}")
    for row in doc["results"]:
        print(row["title"], row["url"], sep=" • ")
        if "handle" in row:
            print("  " + row["handle"])
        else:
            print("  AUD", row["price_aud"])
            if row["regular_price_aud"]:
                print("  Regular AUD", row["regular_price_aud"])
            for name, value in row["specifications"].items():
                print(" ", name, value or "unknown")


def main(argv):
    url = SITE
    retry = None

    def metadata():
        return provenance(url, "Highgrove Bathrooms")

    try:
        args, url = request(argv)
        options = dict(timeout=10, allowed_hosts={HOST}, max_bytes=6_000_000)
        if args.command == "search":
            rows, info = suggestions(empty_page.no_error(nzfetch.fetch_json(url, **options, same_page=True)), args.limit)
        else:
            page = nzfetch.fetch_text(url, **options, same_page=True)
            rows, info = product(page, url)
        doc = result_envelope(rows, dict(metadata(), **info, returned=len(rows)))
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
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError) as exc:
        code, message = 6, f"Unexpected Highgrove response: {exc}"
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
