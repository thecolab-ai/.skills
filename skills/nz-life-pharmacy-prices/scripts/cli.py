#!/usr/bin/env python3
"""Check the initial SKU and NZD price on a Life Pharmacy NZ product page."""
import argparse
from decimal import Decimal
import html
from html.parser import HTMLParser
from http.client import HTTPException
import json
from pathlib import Path
import re
import sys
from urllib.error import HTTPError
from urllib.parse import parse_qsl, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

SHOP = "https://www.lifepharmacy.co.nz/"
OWNER = "Life Pharmacy NZ"
NOTE = ("Initial SKU only, NZD. Price date unknown. Store prices can vary. "
        "Stock, later promotions and checkout charges unknown. Personal non-commercial use.")
PRICE = r"([0-9]+\.[0-9]{2})"


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def product_url(value):
    handle = value
    if value.startswith(SHOP + "products/"):
        handle = value.removeprefix(SHOP + "products/").removesuffix("?country=NZ").removesuffix("/")
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,254}", handle):
        raise Invalid("Supply a product handle or clean Life Pharmacy NZ product URL without variant or tracking parameters")
    return SHOP + "products/" + handle


def label(value):
    value = " ".join(html.unescape(value).split())
    if not value or "\ufffd" in value:
        raise ValueError("unreadable product label")
    return value


def panel(source):
    block = re.fullmatch(
        r'\s*<div\s+class="price"\s+data-price="([0-9]{1,12})"\s+data-compare-at-price="([0-9]{1,12})"\s*>'
        r'\s*<div\s*(class="price__sale")?>\s*<span>\s*\$' + PRICE + r'\s*</span>'
        r'(?:\s*<s\s+class="text-sm">\s*\$' + PRICE + r'\s*</s>)?\s*</div>\s*</div>\s*', source)
    if not block:
        raise ValueError("missing or changed price markup")
    cents, compare, sale, current, previous = block.groups()
    if (Decimal(current) <= 0 or int(cents) != Decimal(current) * 100
            or int(compare) != Decimal(previous or current) * 100
            or bool(sale) != bool(previous) or (previous and Decimal(previous) <= Decimal(current))):
        raise ValueError("ambiguous or inconsistent price")
    return current, previous


def structured(main, url, sku):
    products = []
    for raw in re.findall(r'<script type="application/ld\+json">(.*?)</script>', main, re.S):
        # The store sometimes emits a bare GTIN with a leading zero, invalid in JSON.
        raw = re.sub(r'("gtin12"\s*:\s*)(0[0-9]{11})(?=\s*[,}])', r'\1"\2"', raw)
        entry = json.loads(raw, parse_float=Decimal)
        if isinstance(entry, dict) and entry.get("@type") == "Product":
            products.append(entry)
    product, = products
    if product.get("url") != url or not isinstance(product.get("offers"), list):
        raise ValueError("unexpected structured product")
    offer, = [o for o in product["offers"] if isinstance(o, dict) and o.get("sku") == sku]
    amount = str(offer.get("price"))
    if (offer.get("@type") != "Offer" or offer.get("priceCurrency") != "NZD"
            or not re.fullmatch(r"[0-9]{1,9}(?:\.[0-9]{1,2})?", amount) or Decimal(amount) <= 0):
        raise ValueError("unverified structured price")
    return f"{Decimal(amount):.2f}"


class PagingGuard(HTMLParser):
    def handle_starttag(self, tag, attrs):
        if any(key == "rel" and value and "next" in value.casefold().split() for key, value in attrs):
            raise ValueError("Unexpected pagination")

    def check(self, page):
        try:
            self.feed(page)
            self.close()
        except AssertionError as exc:
            raise ValueError("Malformed HTML declaration") from exc


def parse(page, url):
    PagingGuard().check(page)
    if (not page.rstrip().endswith("</html>")
            or re.findall(r'<link rel="canonical" href="([^"]+)"', page) != [url]
            or re.findall(r'Shopify.currency = \{"active":"([^"]+)"', page) != ["NZD"]):
        raise ValueError("unexpected product, currency or incomplete page")
    main, = re.findall(r"<main\b.*?</main>", page, re.S)
    title, = re.findall(r'<h1 class="product-template__title[^"]*">([^<>]+)</h1>', main)
    sticky, = re.findall(r'<span class="sticky-atc__title">([^<>]+)</span>', main)
    sku, = re.findall(r'<span x-text="\$store.product.selectedVariant.sku">([^<>]+)</span>', main)
    if label(title) != label(sticky) or not re.fullmatch("[A-Za-z0-9_-]+", sku):
        raise ValueError("product name or SKU unclear")
    detail, = re.findall(r'<div class="product-template__price">(.*?)\s*'
                         r'<div class="product-template__instalments">', main, re.S)
    floating, = re.findall(r'<span class="sticky-atc__price" id="sticky-atc-price">(.*?)</span>\s*</div>'
                           r'\s*<div class="sticky-atc__action">', main, re.S)
    current, previous = panel(detail)
    if panel(floating) != (current, previous):
        raise ValueError("product and floating price panels disagree")
    try:
        extra = structured(page, url, sku)
    except (ValueError, RecursionError):
        extra = None
    return dict(title=label(title), sku=sku, displayed_nzd=current, crossed_out_nzd=previous,
                structured_nzd=extra, prices_differ=extra != current if extra else None)


def same_product(final, base):
    target = urlsplit(final)
    return (target._replace(query="", fragment="").geturl().removesuffix("/") == base
            and parse_qsl(target.query, keep_blank_values=True) == [("country", "NZ")])


def missing_product(exc, base):
    # A generic 404 or a 404 after a redirect elsewhere cannot identify a missing product.
    if exc.status != 404 or exc.limited or not isinstance(exc.__cause__, HTTPError):
        return False
    try:
        if not same_product(exc.__cause__.geturl(), base):
            return False
        page = nzfetch.error_reply(exc, max_bytes=4_000_000).decode("utf-8")
        PagingGuard().check(page)
    except (HTTPException, OSError, ValueError):
        return False
    return (page.rstrip().endswith("</html>") and page.count("</html>") == 1
            and len(re.findall(r"<title\b", page.partition("</head>")[0], re.I)) == 1
            and re.findall(r'<link rel="canonical" href="([^"]+)"', page) == [SHOP + "404"]
            and re.search(r"<title>\s*404 Not Found\s*&ndash; Life Pharmacy</title>", page) is not None)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("product", help="handle or canonical NZ product URL")
    parser.add_argument("--json", action="store_true")
    url = SHOP
    try:
        args = parser.parse_args(argv)
        base = product_url(args.product)
        url = base + "?country=NZ"
        body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"www.lifepharmacy.co.nz"}, timeout=15,
                                             max_bytes=4_000_000, expect_json=False)
        if not same_product(final, base):
            raise ValueError("Unexpected product or country redirect")
        row = parse(body.decode("utf-8", "replace"), base)
        skipped = [] if row["structured_nzd"] else [f"Structured offer for SKU {row['sku']} unverified"]
        meta = provenance(url, OWNER)
        meta.update(currency="NZD", effective_date=None, warning=NOTE, total=1, returned=1,
                    paging_complete=True, partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
        return result_envelope([row], meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        if missing_product(exc, base):
            return error_envelope(2, "Product not found. Check the handle.", provenance(url, OWNER))
        if isinstance(exc, nzfetch.UnexpectedReply):
            return error_envelope(6, "Invalid product page", provenance(url, OWNER))
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify Life Pharmacy price: {exc}", provenance(url, OWNER))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta, row = data["meta"], data["results"][0]
        print(OWNER, meta["source_url"], "retrieved", meta["retrieved_at"])
        print(NOTE)
        print(row["title"], "SKU", row["sku"], "displayed NZD", row["displayed_nzd"])
        if row["crossed_out_nzd"]:
            print("Crossed out NZD", row["crossed_out_nzd"])
        if row["prices_differ"]:
            print("Structured offer differs, NZD", row["structured_nzd"])
        if meta["partial"]:
            print("Partial.", *meta["skipped"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
