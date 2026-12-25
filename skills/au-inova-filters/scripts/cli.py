#!/usr/bin/env python3
"""Read replacement filters listed by INOVA Australia under one purifier series."""
import argparse
from datetime import datetime, timezone
import html
import json
from pathlib import Path
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "inovaairpurifiers.com.au"
BASE = f"https://{HOST}"
COLLECTION = BASE + "/collections/"
SERIES = {
    "elevate": ("elevate-series-replacement-filters", "Elevate Series Replacement Filters"),
    "e7": ("e7-filters", "E7 Replacement Filters"),
    "e8": ("e8-filters", "E8 Replacement Filters"),
    "e20": ("e20-filters", "E20 Filter Replacement"),
    "de20": ("de20-filters", "DE20 Filter Replacement"),
    "airlite": ("inova-airlite-replacement-filters", "INOVA AirLite Replacement Filters"),
    "mini": ("portable-replacement-filters", "INOVA Mini Replacement Filters"),
    "virus": ("vseries-filters", "Virus Series Filter Replacement"),
}
NOTE = ("AUD including GST unless stated otherwise. Listed collection only. Exact model fit, "
        "physical stock, shipping and update dates unknown. Feed timestamps reflect retrieval. "
        "Availability is the online variant flag.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def cards(page, url, title):
    require(f'rel="canonical" href="{url}"' in page and "</html>" in page, "Wrong or truncated collection")
    require('Shopify.currency = {"active":"AUD"' in page, "Unverified currency")
    empty_page.whole_list(page)
    require('class="pagination__list' not in page, "Unexpected pagination")
    heading, = re.findall(r'<h1 class="collection-hero__title">(.*?)</h1>', page, re.S)
    require(clean(heading) == "Collection: " + title, "Changed collection heading")
    if "collection--empty" in page:
        empty, = re.findall(r'<div class="collection collection--empty[^"]*" id="product-grid"[^>]*>\s*'
                            r'<div class="loading-overlay gradient"></div>\s*'
                            r'<div class="title-wrapper center">.*?</div>\s*</div>', page, re.S)
        require(page.count('id="product-grid"') == 1 and 'class="grid__item' not in page, "Conflicting card grid")
        require("No products found" in clean(empty), "Changed empty notice")
        empty_page.check(page, region="#product-grid", notice="No products found")
        return []
    grid, = re.findall(r'<ul\b[^>]*id="product-grid"[^>]*>(.*?)</ul>', page, re.S)
    items = re.findall(r'<li\s+class="grid__item[^"]*"[^>]*>(.*?)</li>', grid, re.S)
    require(len(items) == len(re.findall(r"<li\b", grid)) == grid.count("</li>"), "Incomplete card grid")
    require(items, "Card grid holds no cards and no empty notice")
    return items


def product(card, item):
    handle = item["handle"]
    require(re.fullmatch(r"[a-z0-9-]+", handle), "Bad handle")
    title = item["title"]
    labels = re.findall(r'<a\b[^>]*class="full-unstyled-link"[^>]*>(.*?)</a>', card, re.S)
    require(title and "\ufffd" not in title and {clean(x) for x in labels} == {title}, "Product name mismatch")
    variant, = item["variants"]
    require(variant["product_id"] == item["id"] and variant["title"] == "Default Title", "Changed variants")
    price = variant["price"]
    sale, = re.findall(r'<span class="price-item price-item--sale price-item--last">(.*?)</span>', card, re.S)
    require(re.fullmatch(r"\d+\.\d\d", price) and clean(sale) == "$" + price, "Price mismatch")
    sku, available = variant.get("sku"), variant.get("available")
    if not isinstance(sku, str) or not sku.strip() or "\ufffd" in sku:
        sku = None
    if not isinstance(available, bool) or (available and "sold out" in clean(card).lower()):
        available = None
    return dict(title=title, sku=sku, price_aud=price, online_available=available,
                updated_at=None, url=BASE + "/products/" + handle)


def parse(page, payload, series):
    slug, title = SERIES[series]
    grid = cards(page, COLLECTION + slug, title)
    products = payload["products"]
    require(set(payload) == {"products"}, "Unexpected field in the product feed")
    require(isinstance(products, list) and len(products) == len(grid) < 250, "Collection count mismatch")
    by_handle = {}
    for item in products:
        if isinstance(item, dict) and isinstance(item.get("handle"), str):
            by_handle.setdefault(item["handle"], []).append(item)
    rows, skipped, uncertain, seen = [], [], [], set()
    for pos, card in enumerate(grid, 1):
        try:
            handle, = set(re.findall(r'href="/products/([^"]+)"', card))
            item, = by_handle[handle]
            row = product(card, item)
            require(row["url"] not in seen, "Duplicate listing")
        except (ValueError, KeyError, TypeError, OverflowError):
            skipped.append(pos)
            continue
        seen.add(row["url"])
        if row["sku"] is None or row["online_available"] is None:
            uncertain.append(pos)
        rows.append(row)
    require(rows or not grid, "No verifiable filter listings")
    return rows, skipped, uncertain


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("series", type=str.lower, choices=SERIES)
    parser.add_argument("--json", action="store_true")
    meta = provenance(COLLECTION + "replacement-filters", "INOVA Air Purifiers Australia",
                      licence="© Inova. All rights reserved.")
    try:
        args = parser.parse_args(argv)
        slug, title = SERIES[args.series]
        url = COLLECTION + slug
        feed = url + "/products.json?limit=250"
        meta.update(source_url=url, feed_url=feed)
        page = nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=15, max_bytes=1_500_000, same_page=True)
        payload = empty_page.no_error(nzfetch.fetch_json(feed, allowed_hosts={HOST}, timeout=15, max_bytes=1_500_000, same_page=True))
        now = datetime.now(timezone.utc)
        rows, skipped, uncertain = parse(page, payload, args.series)
        note = NOTE
        if not rows:
            note += " No filters listed. Availability is unknown."
        if args.series == "elevate":
            note += " The Elevate collection description also names Core Series. Confirm the model."
        if args.series == "virus":
            note += " The Virus Series page groups several models. Keep each product title with its price."
        meta.update(retrieved_at=now.isoformat(timespec="seconds").replace("+00:00", "Z"),
                    latest_data=None, currency="AUD", collection=title,
                    total=len(rows) + len(skipped), returned=len(rows), paging_finished=True,
                    partial=bool(skipped or uncertain), skipped_count=len(skipped), skipped_positions=skipped,
                    unknown_field_positions=uncertain, note=note)
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError) as exc:
        return error_envelope(6, f"Cannot verify INOVA collection: {exc}", meta)


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(m["source_url"], doc["error"]["message"], file=sys.stderr)
    else:
        print(m["collection"], m["source_url"], "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "listings on one page.", m["note"])
        if m["partial"]:
            print("Partial. Skipped positions", m["skipped_positions"], "unknown fields at", m["unknown_field_positions"])
        for r in doc["results"]:
            print(r["title"], "| SKU", r["sku"] or "unknown", "| AUD", r["price_aud"],
                  "| Online", {True: "available", False: "unavailable", None: "unknown"}[r["online_available"]],
                  r["url"])
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
