#!/usr/bin/env python3
"""Read Devonport Chocolates' online retail collection and its variant prices."""
import unicodedata
import argparse
from collections import Counter, defaultdict
from decimal import Decimal
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qsl, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import provenance, result_envelope, error_envelope

# The rel attribute can contain several space-separated tokens in any order.
NEXT_REL = r"""\srel\s*=\s*(?:["'](?:[^"'<>]*\s)?)?next(?=[\s"'/>])"""
HOST = "www.devonportchocolates.co.nz"
BASE = "https://" + HOST
LIST = BASE + "/collections/all"
FEED = LIST + "/products.json?limit=250&page="
OWNER = "Devonport Chocolates"
OPTIONS = dict(allowed_hosts={HOST}, timeout=16, max_bytes=3000000)
AMOUNT = r"(?:0|[1-9]\d*)\.\d{2}"
HIDDEN = re.compile(r"<(?:template|s|strike|del|script|noscript)\b|\bhidden\b|display\s*:\s*none|line-through", re.I)


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def require(ok):
    if not ok:
        raise ValueError("Unverified product data")


def clean(value):
    require(isinstance(value, str) and value.strip() and "\ufffd" not in value)
    return " ".join(value.split())


def listing(page, number):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    path = LIST + (f"?page={number}" if number > 1 else "")
    require("</html>" in page and re.findall(r'<link rel="canonical" href="([^"]+)"', page) == [path])
    total, = re.findall(r'<span class="subheading sm-max:hidden">(\d+) products?</span>', page)
    if total == "0":
        page = re.sub(r"<(script|template)\b.*?</\1>", "", page, flags=re.S | re.I)
        notice = (r'<div class="collection__inner">\s*<div class="empty-state empty-state--sm">\s*'
                  r'<div class="prose prose-justify-center prose--compact">\s*'
                  r'<p>No products match those filters\.</p>')
        require(number == 1 and len(re.findall(notice, page)) == 1
                and '<span class="subheading sm-max:hidden">0 products</span>' in page)
        require(not re.search(r"""<product-(?:list|card)\b|""" + NEXT_REL
                              + r"""|<a\b[^>]*href\s*=\s*['"][^'"]*[?&]page=\d|maintenance|service unavailable|unable to load""",
                              html.unescape(page), re.I))
        return [], 0, False
    grid, = re.findall(r"<product-list\b[^>]*>.*?</product-list>", page, re.S)
    cards = re.findall(r"<product-card\s.*?</product-card>", grid, re.S)
    outside = re.sub(r"<product-card\s.*?</product-card>", "", grid, flags=re.S)
    require(cards)
    require(len(cards) == grid.count("</product-card>") == grid.count("<product-card "))
    require(not HIDDEN.search(outside) and "/products/" not in outside)
    nxt = re.findall(NEXT_REL, page, re.I)
    if nxt:
        expected = f"/collections/all?page={number + 1}"
        links = re.findall(r'<(?:link|a) [^>]*rel="next"[^>]*href="([^"]+)"', page)
        require(len(links) == len(nxt) and all(link.split("#")[0] == expected for link in links))
    return cards, int(total), bool(nxt)


def card_info(card):
    key, = re.findall(r'<product-card\s[^>]*\bhandle="([a-z0-9-]+)"', card)
    (link, title), = re.findall(r'<a href="([^"]+)" class="product-title [^"]+"[^>]*>([^<]+)</a>', card)
    require(link == "/products/" + key and not HIDDEN.search(card))
    price, = re.findall(r'<sale-price\b[^>]*>\s*<span class="sr-only">Sale price</span>\$(' + AMOUNT + r')</sale-price>', card)
    require(card.count("<sale-price") == 1)
    badge = re.findall(r"<sold-out-badge\b[^>]*>(.*?)</sold-out-badge>", card, re.S)
    require(badge in ([], ["Sold out"]) and card.count("<sold-out-badge") == len(badge))
    return key, clean(html.unescape(title)), price, bool(badge)


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != expected.scheme or actual.hostname != expected.hostname
            or actual.port not in (None, 443) or actual.username is not None
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or sorted(parse_qsl(actual.query, keep_blank_values=True)) !=
               sorted(parse_qsl(expected.query, keep_blank_values=True))):
        raise ValueError("Source redirected to a different page or query")
    return body.decode("utf-8", "replace")


def fetch_json(url, **options):
    return json.loads(fetch_text(url, accept="application/json,*/*", expect_json=True, **options))


def get_cards():
    all_cards, total = [], None
    for number in range(1, 21):
        url = LIST + (f"?page={number}" if number > 1 else "")
        cards, count, more = listing(fetch_text(url, **OPTIONS), number)
        require(total is None or total == count)
        total = count
        all_cards.extend(cards)
        require(len(all_cards) < total if more else len(all_cards) == total)
        if not more:
            return all_cards, number
    raise ValueError("Incomplete collection")


def get_products(expect_empty=False):
    products = defaultdict(list)
    for number in range(1, 21):
        reply = fetch_json(FEED + str(number), **OPTIONS)
        batch = reply["products"]
        require(batch or reply == {"products": []})
        require(isinstance(batch, list) and len(batch) <= 250)
        require(not expect_empty or not batch)
        for item in batch:
            if isinstance(item, dict) and isinstance(item.get("handle"), str):
                products[item["handle"]].append(item)
        if len(batch) < 250:
            return products, number
    raise ValueError("Incomplete product feed")


def option(product, variant):
    require(type(variant["id"]) is int and variant["id"] > 0 and type(variant["available"]) is bool)
    require(type(product["id"]) is int and variant["product_id"] == product["id"])
    price = variant["price"]
    require(re.fullmatch(AMOUNT, price))
    name = clean(variant["title"])
    return dict(option=None if name == "Default Title" else name, price_nzd=price,
                online_available=variant["available"], updated_at=None,
                url=f"{BASE}/products/{product['handle']}?variant={variant['id']}")


def reconcile(cards, products):
    found, skipped = [], []
    for pos, card in enumerate(cards, 1):
        try:
            found.append(card_info(card))
        except (ValueError, TypeError):
            label = re.search(r'\bhandle="([a-z0-9-]+)"', card)
            skipped.append(label[1] if label else f"Card {pos}")
    counts = Counter(k for k, *_ in found)
    rows = []
    for key, title, price, sold_out in found:
        try:
            require(counts[key] == 1)
            item, = products[key]
            require(clean(item["title"]) == title)
            variants = item["variants"]
            require(isinstance(variants, list) and variants)
            options, failed = [], []
            ids = Counter(v["id"] for v in variants if isinstance(v, dict) and type(v.get("id")) is int)
            for pos, variant in enumerate(variants, 1):
                try:
                    value = option(item, variant)
                    require(ids[variant["id"]] == 1)
                    options.append(value)
                except (TypeError, KeyError, ValueError):
                    failed.append(f"{key} option {pos}")
            require(options)
            available = any(o["online_available"] for o in options)
            require(not (sold_out and available))
            require(sold_out or available or failed)
            lowest = min(Decimal(o["price_nzd"]) for o in options)
            require(Decimal(price) <= lowest if failed else Decimal(price) == lowest)
            skipped.extend(failed)
            rows.append(dict(title=title, url=BASE + "/products/" + key,
                             displayed_nzd=price, sold_out=sold_out, options=options))
        except (TypeError, KeyError, ValueError):
            skipped.append(key)
    require(rows or (not cards and not products))
    return rows, skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--title", help="Case-insensitive part of a product title")
    parser.add_argument("--json", action="store_true", help="JSON is the default output")
    try:
        args = parser.parse_args(argv)
        term = plain(args.title)
        if args.title is not None and not any(c.isalnum() for c in term):
            raise Invalid("Supply product title text")
        cards, pages = get_cards()
        products, feed_pages = get_products(not cards)
        rows, skipped = reconcile(cards, products)
        selected = [r for r in rows if term in plain(r["title"])]
        meta = provenance(LIST, OWNER)
        meta["latest_data"] = None
        meta.update(currency="NZD", timezone="Pacific/Auckland", listed=len(cards), returned=len(selected),
                    collection_pages=pages, feed_url=FEED + "1", feed_pages=feed_pages,
                    paging_complete=True, partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    match="matched" if selected else ("unknown" if skipped else "no match"),
                    warning="Online listings only. Feed times can reflect retrieval. Product dates and stock or price freshness unknown. "
                            "Shop prices, quantities, dispatch and final costs unknown. Shipping excluded unless stated.")
        if not cards:
            meta["warning"] += " None listed. Product availability unknown."
        if not selected and skipped:
            return error_envelope(6, "No verified match in incomplete collection", meta)
        return result_envelope(selected, meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), provenance(LIST, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        return error_envelope(code, str(exc) if code == 2 else "Cannot verify collection or prices", provenance(LIST, OWNER))


if __name__ == "__main__":
    data = lookup(sys.argv[1:])
    print(json.dumps(data, ensure_ascii=False))
    sys.exit(data.get("error", {}).get("code", 0))
