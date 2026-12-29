#!/usr/bin/env python3
"""Read Lifely Australia's public search suggestions and product pages."""
import argparse
import html
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "lifely.com.au"
SITE = "https://" + HOST
HANDLE = re.compile(r"[a-z0-9][a-z0-9_-]{0,249}")
SEARCH_NOTE = "Predictive suggestions only. Total matches and further results unknown."
PRODUCT_NOTE = "Storefront labels only. No coupons, delivery date or price/stock update time."


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def request(argv):
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    search = sub.add_parser("search", help="Predictive product suggestions", allow_abbrev=False)
    search.add_argument("query", help="Furniture name or SKU keywords")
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


def options(page):
    select = re.findall(r'<select\s+name="id"\s+id="Variants-[^>]+>(.*?)</select>', page, re.S)
    require(len(select) == 1, "Missing or ambiguous product selector")
    variants = {}
    for attrs, text in re.findall(r"<option([^>]*)>(.*?)</option>", select[0], re.S):
        key = re.search(r'value="(\d+)"', attrs)
        require(key and key[1] not in variants, "Invalid variant ID")
        variants[key[1]] = (clean(text), "selected" in attrs, "disabled" in attrs)
    require(len(variants) == select[0].count("<option") and sum(v[1] for v in variants.values()) == 1,
            "Incomplete product selector")
    return variants


def stock_labels(page):
    matches = re.findall(
        r'<div class="InventoryManagment_sec_(\d+)"[^>]*>\s*'
        r'<span data-stock-type="([^"]+)">([^<]+)</span>\s*</div>', page)
    require(matches and len(matches) == page.count('class="InventoryManagment_sec_'), "Missing stock labels")
    labels = {}
    for key, kind, value in matches:
        stock = clean(value)
        require(key not in labels and kind.replace(" ", "") == stock.replace("-", "").replace(" ", ""),
                "Duplicate or conflicting stock labels")
        require(stock in {"Pre-Order", "In Stock", "Sold Out", "Out of Stock"}, "Unknown stock label")
        labels[key] = stock
    return labels


def detail(data, page, handle):
    product = data["product"]
    require(product["handle"] == handle, "Unexpected product")
    updated = label(product, "updated_at")
    require(datetime.fromisoformat(updated.replace("Z", "+00:00")).tzinfo, "Unknown date zone")
    url = SITE + "/products/" + handle
    variants = options(page)
    require(f'<link rel="canonical" href="{url}">' in page and "</html>" in page
            and '<meta property="og:price:currency" content="AUD">' in page,
            "Incomplete page, wrong item or unexpected currency")
    kind = product.get("product_type", "")
    swatch = isinstance(kind, str) and kind.endswith("Fabric Swatches")
    unlabelled = (swatch or kind == "Gift Card") and "InventoryManagment_sec_" not in page
    badges = dict.fromkeys(variants) if unlabelled else stock_labels(page)
    source = product["variants"]
    require(isinstance(source, list) and source and len(source) == len(variants)
            and {str(v["id"]) for v in source} == set(variants) == set(badges), "Incomplete variant list")
    rows = []
    for item in source:
        key = str(item["id"])
        text, _, disabled = variants[key]
        title, price = label(item, "title"), label(item, "price")
        require(item["price_currency"] == "AUD" and re.fullmatch(r"[0-9]+\.[0-9]{2}", price)
                and (int(price.replace(".", "")) > 0 or (swatch and price == "0.00")), "Invalid AUD price")
        option, _, shown = text.rpartition(" - $")
        if disabled:
            option, _, marker = option.rpartition(" - ")
            require(marker.casefold() == "sold out", "Missing sold-out marker")
        grouped = format(int(price[:-3]), ",") + price[-3:]
        require(option == " ".join(title.split()) and shown in {price, grouped},
                "Page and product feed disagree")
        stock = badges[key]
        require(unlabelled or disabled == (stock in {"Sold Out", "Out of Stock"}), "Stock label and selector disagree")
        rows.append(dict(title=label(product, "title"), option=title if title != "Default Title" else None,
                         sku=label(item, "sku"), price_aud=price, stock_label=stock, url=url + "?variant=" + key))
    note = PRODUCT_NOTE + (" No stock badges. Availability unknown." if unlabelled else "")
    return rows, dict(total=len(rows), complete=not unlabelled, latest_data=None, note=note, product_page=url)


def render(doc):
    meta = doc["meta"]
    print(f"Lifely Australia • {meta['retrieved_at']} • {meta['source_url']}")
    print(f"{meta['returned']} returned • {meta['note']}")
    for row in doc["results"]:
        print(f"{row['title']} • {row['url']}")
        if "sku" in row:
            print(f"  {row['sku']} • {row['option'] or 'Default option'} • AUD {row['price_aud']} • {row['stock_label'] or 'Availability unknown'}")
        else:
            print("  " + row["handle"])


def main(argv):
    url = SITE
    retry = None

    def metadata():
        return provenance(url, "Lifely Australia")

    try:
        args, url = request(argv)
        options = dict(timeout=10, allowed_hosts={HOST}, max_bytes=6_000_000)
        if args.command == "search":
            rows, info = suggestions(empty_page.no_error(nzfetch.fetch_json(url, **options, same_page=True)), args.limit)
        else:
            page = nzfetch.fetch_text(url, **options, same_page=True)
            url += ".json"
            rows, info = detail(empty_page.no_error(nzfetch.fetch_json(url, **options, same_page=True)), page, args.handle)
        doc = result_envelope(rows, dict(metadata(), **info, returned=len(rows), price_stock_as_of=None))
        code = 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        retry = exc.retry_after
        redirect = urlsplit(exc.refused_redirect or "")
        if isinstance(exc, nzfetch.Blocked):
            code, message = 4, f"network error: blocked: {exc}"
        elif redirect.scheme == "https" and redirect.netloc == "lifelyhome.co.nz":
            code, message = 5, ("Lifely's Australian storefront is unavailable from this connection. "
                                "The store redirected to its New Zealand site.")
        elif exc.refused_redirect:
            code, message = 6, f"Unexpected storefront redirect: {exc}"
        elif exc.status == 404 and args.command == "product" and not exc.limited:
            code, message = 2, "Product handle not found (HTTP 404)"
        elif isinstance(exc, (nzfetch.UnexpectedReply, nzfetch.ResponseTooLarge)):
            code, message = 6, f"Invalid reply: {exc}"
        else:
            code, message = 5, f"network error: {exc}"
    except (ValueError, KeyError, TypeError, RecursionError) as exc:
        code, message = 6, f"Unexpected Lifely response: {exc}"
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
