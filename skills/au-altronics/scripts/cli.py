#!/usr/bin/env python3
"""Check Altronics Australia store and delivery labels and quantity pricing."""
import argparse
import html
import json
import re
import sys
import unicodedata
from decimal import Decimal
from pathlib import Path
from urllib.parse import unquote, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

ROOT = "https://www.altronics.com.au/product/"
LOCATIONS = {"Auburn, NSW", "Airport West, VIC", "Prospect, SA", "Virginia, QLD", "Springvale, VIC",
             "Myaree, WA", "Northbridge, WA", "Balcatta, WA", "Cannington, WA", "Midland, WA",
             "Joondalup, WA", "Delivery"}
NOTE = ("Undated Altronics direct prices including GST. Stock indicators only, no quantities, "
        "reservation, delivery estimate or reseller prices.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def require(value, message):
    if not value:
        raise ValueError(message)


def plain(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def one(pattern, text):
    matches = re.findall(pattern, text, re.S)
    require(len(matches) == 1, "Missing or ambiguous product field")
    return matches[0]


def locations(section, skipped):
    # The site maps icon-low-stock to Out of Stock. Use the actual shop legend.
    legend = one(r'<div class="stock-legend">(.*?)</div>', section)
    pairs = re.findall(r'<span class="location-icon ([a-z-]+)"></span>\s*'
                       r'<span class="status-[a-z-]+">([^<]+)</span>', legend)
    labels = dict(pairs)
    require(len(pairs) == len(labels) == legend.count('class="location-icon ') == 3 and
            set(labels.values()) == {"In Stock", "Low - Call", "Out of Stock"}, "Changed stock legend")
    group = one(r'<ul class="stock-location-list">(.*?)</ul>', section)
    members = re.findall(r'<li\b[^>]*>.*?</li>', group, re.S)
    require(len(members) == group.count("<li") and len(members) <= len(LOCATIONS),
            "Unexpected location list")
    result = []
    remaining = LOCATIONS.copy()
    seen = set()
    for member in members:
        # A second listing is ambiguous even if one of its icons is unreadable.
        for name in re.findall(r'\bdata-store-name="([^"]+)"', member):
            require(name not in seen, "Repeated location")
            seen.add(name)
        match = re.fullmatch(r'<li class="stock-location-item store-selection-item"[^>]*data-store-name="([^"]+)">\s*'
                             r'<span class="location-icon ([a-z-]+)"></span>\s*'
                             r'<span class="location-text">([^<]+)</span>\s*</li>', member)
        if not match or match[1] != match[3] or match[2] not in labels or match[1] not in LOCATIONS:
            continue
        remaining.remove(match[1])
        result.append(dict(location=match[1], stock_label=labels[match[2]]))
    require(result, "No verified stock locations")
    skipped.extend(sorted(remaining))
    return result


def dollars(raw):
    require(re.fullmatch(r"\$(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)\.[0-9]{2}", raw), "Missing dollar amount")
    amount = raw[1:].replace(",", "")
    require(Decimal(amount) > 0, "Invalid price")
    return amount


def bulk_price(cell):
    current = r'<span class="bulk-pricing-current">([^<]+)</span>'
    regular = re.fullmatch(current, cell.strip())
    if regular:
        return dollars(plain(regular[1])), None
    sale = re.fullmatch(r'<div class="bulk-pricing-price">\s*' + current +
                        r'\s*<span class="bulk-pricing-old">((?:<s>)?[^<]+(?:</s>)?)</span>\s*</div>', cell.strip())
    require(sale, "Unexpected bulk price cell")
    return dollars(plain(sale[1])), dollars(plain(sale[2]))


def prices(section, skipped):
    require(section.count('class="now-price"') == 1, "Missing or ambiguous current price")
    was = None
    if 'class="then-price"' in section:
        now, old = one(r'<mark class="now-price">([^<]+)</mark>\s*'
                       r'<del class="then-price">([^<]+)</del>', section)
        was = dollars(plain(old))
    else:
        now = one(r'<span class="now-price">([^<]+)</span>', section)
    price = dollars(plain(now))
    require("All Prices Shown are (inc GST)" in section, "Missing GST label")
    table = one(r'<table class="bulk-pricing-table">(.*?)</table>', section)
    rows = re.findall(r'<tr\b[^>]*>.*?</tr>', table, re.S)
    require(rows and len(rows) == table.count("<tr"), "Unexpected bulk price table")

    def cells(row):
        return one(r'^<tr>\s*<td class="bulk-pricing-qty">([^<]+)</td>\s*'
                   r'<td class="bulk-pricing-value">(.*?)</td>\s*</tr>$', row)

    unit, amount = cells(rows[0])
    require(plain(unit) == "ea" and bulk_price(amount) == (price, was), "Unexpected each price")
    last = 1
    tiers = []
    for i, row in enumerate(rows[1:], 2):
        quantities = re.findall(r'<td class="bulk-pricing-qty">([^<]*)</td>', row)
        require(len(quantities) <= 1, "Ambiguous quantity breaks")
        qty = plain(quantities[0]) if quantities else ""
        require(qty != "ea", "Repeated each price")
        if not re.fullmatch(r"[1-9][0-9]*\+", qty):
            skipped.append(f"Bulk price row {i} {qty}".strip())
            continue
        # Check the ordering even when this tier's price cannot be read.
        require(int(qty[:-1]) > last, "Ambiguous quantity breaks")
        last = int(qty[:-1])
        try:
            _, value = cells(row)
            current, previous = bulk_price(value)
        except ValueError:
            skipped.append(f"Bulk price row {i} {qty}".strip())
            continue
        tier = dict(quantity=qty, each_aud=current)
        if previous:
            tier["was_aud"] = previous
        tiers.append(tier)
    return price, was, tiers


def parse(text, url):
    text = visible_html(text, keep_scripts=True, prices=True,
                        retain_hidden=r'^<div class="stock-location-dropdown" style="display: none;">$')
    require("</html>" in text.lower() and "\ufffd" not in text, "Incomplete product page")
    require(not re.search(r"""\brel\s*=\s*(?:["'](?:[^"']*\s)?)?next\b""", text, re.I),
            "Paginated product page")
    products = []
    for raw in re.findall(r'<script type="application/ld\+json">(.*?)</script>', text, re.S):
        data = json.loads(raw)
        if isinstance(data, dict) and data.get("@type") == "Product":
            products.append(data)
    require(len(products) == 1, "Missing or ambiguous product")
    page = re.sub(r"<(script|style|svg)\b[^>]*>.*?</\1>", "", text, flags=re.S | re.I)
    title = plain(one(r'<h1>\s*([^<]+)</h1>', page.partition('<div class="product-prices-box">')[0]))
    sku = plain(one(r'<span class="value" id="sku-[0-9]+">([^<]+)</span>', page))
    item = products[0]
    offer = item["offers"]
    require(title and title == plain(item["name"]) and sku and sku == item["sku"]
            and offer["url"] in (url, url + "/"), "Different product returned")
    # Other cards below the main offer have their own stock lists and legends.
    page = page.split('<div class="product-item"', 1)[0]
    section = one(r'<div class="product-prices-box">(.*?<div class="stock-legend">.*?</div>)', page)
    skipped = []
    rows = locations(section, skipped)
    price, was, tiers = prices(section, skipped)
    require(offer["@type"] == "Offer" and offer["priceCurrency"] == "AUD" and offer["price"] == price,
            "Inconsistent AUD price")
    gtin = item.get("gtin")
    brands = item.get("brand")
    brand = None
    if isinstance(brands, list) and len(brands) == 1 and isinstance(brands[0], dict):
        if isinstance(brands[0].get("name"), str):
            brand = plain(brands[0]["name"]) or None
    if not isinstance(gtin, str) or not re.fullmatch(r"[0-9]{8}|[0-9]{12,14}", gtin):
        gtin = None
    return rows, dict(brand=brand, gtin=gtin, partial=bool(skipped), skipped=skipped, skipped_count=len(skipped),
                      title=title, sku=sku, each_aud=price, was_aud=was, bulk_prices=tiers,
                      total_locations=len(rows),
                      latest_data=None, paging_complete=True, note=NOTE)


def product_page(url):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"www.altronics.com.au"}, timeout=16,
                                        max_bytes=3_000_000, expect_json=False)
    target = urlsplit(final)
    require(target.scheme == "https" and target.hostname == "www.altronics.com.au"
            and not target.query and unquote(target.path).removesuffix("/") == urlsplit(url).path,
            "Redirect changed the requested product")
    return raw.decode("utf-8", "replace")


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("product", help="Altronics Australia product URL or slug")
    parser.add_argument("--json", action="store_true")
    url = ROOT
    retry = None

    def metadata():
        return provenance(url, "Altronics", licence="© Altronics. All rights reserved.")

    try:
        product = parser.parse_args(argv).product.strip().strip("‘’“”")
        slug = unicodedata.normalize("NFKD", product.removeprefix(ROOT).removesuffix("/"))
        slug = "".join(c for c in slug if not unicodedata.combining(c)).lower()
        slug = re.sub("[‐‑‒–—―−]", "-", slug).replace("’", "").replace("‘", "")
        if not re.fullmatch("[a-z0-9][a-z0-9-]{0,255}", slug):
            raise InputError("Supply the Altronics product link or slug")
        url += slug
        page = product_page(url)
        if len(page) < 10_000 and re.search("challenge|captcha|checking|incapsula|request unsuccessful|support ID",
                                            page, re.I):
            raise nzfetch.Blocked("Access challenge. Try a home connection.")
        rows, info = parse(page, url)
        doc = result_envelope(rows, dict(metadata(), **info))
        code = 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        retry = exc.retry_after
        if isinstance(exc, nzfetch.Blocked):
            code, message = 4, f"network error: blocked: {exc}"
        elif exc.status == 404 and not exc.limited:
            code, message = 2, "Product not found (HTTP 404)"
        elif isinstance(exc, (nzfetch.UnexpectedReply, nzfetch.ResponseTooLarge)):
            code, message = 6, f"Unexpected response: {exc}"
        else:
            code, message = 5, f"network error: {exc}"
    except (ValueError, KeyError, TypeError, RecursionError) as exc:
        code, message = 6, f"Cannot verify Altronics product: {exc}"
    if code:
        doc = error_envelope(code, message, metadata(), retry_after=retry)
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif code:
        print(f"Error: {message} ({url})", file=sys.stderr)
    else:
        meta = doc["meta"]
        print(f"{url} • {meta['retrieved_at']} • {NOTE}")
        print(f"{meta['title']} • SKU {meta['sku']} • AUD {meta['each_aud']} ea")
        if meta["brand"] or meta["gtin"]:
            print("Brand", meta["brand"] or "unknown", "| GTIN", meta["gtin"] or "unknown")
        if meta["partial"]:
            print("Partial. Skipped", meta["skipped_count"], *meta["skipped"], sep=" | ")
        if meta["was_aud"]:
            print("Was AUD", meta["was_aud"], "ea")
        for tier in meta["bulk_prices"]:
            previous = f" (was AUD {tier['was_aud']})" if "was_aud" in tier else ""
            print(f"{tier['quantity']} AUD {tier['each_aud']} ea{previous}")
        print(f"{len(rows)} verified locations")
        for row in rows:
            print(row["location"], row["stock_label"], sep=" | ")
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
