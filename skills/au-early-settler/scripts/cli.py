#!/usr/bin/env python3
"""Check an Early Settler Australia furniture product."""
import argparse
import html
import json
import re
import sys
import unicodedata
from decimal import Decimal
from datetime import date, datetime
from zoneinfo import ZoneInfo
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html  # noqa: E402

ROOT = "https://earlysettler.com.au/products/"
NOTE = ("No update timestamp. Offer metadata date only, not a promotion guarantee. "
        "Carton rows may be incomplete. Assembly details are estimates. "
        "No fit, availability or shipping confirmation.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def require(value, message):
    if not value:
        raise ValueError(message)


def visible(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def one(pattern, text):
    matches = re.findall(pattern, text, re.S)
    require(len(matches) == 1, "Missing or ambiguous product field")
    return matches[0]


def table_rows(page, section, skipped):
    """Read only the specified tab. Never borrow the next tab's table."""
    marker = f'data-label="{section}"'
    require(page.count(marker) == 1, "Missing or ambiguous product tab")
    panel = page.split(marker, 1)[1].split('data-label="', 1)[0]
    table = one(r'<dl class="(?:pdp-tabs__table|product-details__list)">(.*?)</dl>', panel)
    pattern = r'<div\b[^>]*\sclass="(?:pdp-tabs|product-details)__row(?: [^"]*)?"[^>]*>(.*?)</div>'
    blocks = re.findall(pattern, table, re.S)
    require(blocks and not re.sub(pattern, "", table, flags=re.S).strip(), "Unrecognised product table")
    rows = []
    labels_seen = set()
    for index, block in enumerate(blocks, 1):
        if 'class="product-comfort__scale"' in block:
            continue  # The two scale endpoints are not the product's firmness.
        labels = re.findall(r'<dt class="(?:pdp-tabs|product-details)__key">(.*?)</dt>', block, re.S)
        values = re.findall(r'<dd class="(?:pdp-tabs|product-details)__value">(.*?)</dd>', block, re.S)
        label = visible(labels[0]) if len(labels) == 1 else ""
        value = visible(values[0]) if len(values) == 1 else ""
        key = plain(label)
        labels_seen.add(key)
        if not key or not value or (key == "number of cartons" and not re.fullmatch("[0-9]{1,6}", value)):
            skipped.append(f"{html.unescape(section)} row {index} ({label or 'unnamed'})")
            continue
        rows.append(dict(label=label, value=value))
    return rows, labels_seen


def specifications(page, skipped):
    fields = {}
    axes = {"height", "width", "depth"}
    rows, labels = table_rows(page, "Specs &amp; Dimensions", skipped)
    require(labels.issuperset(axes), "Missing main dimensions")
    for row in rows:
        key = plain(row["label"])
        if key in fields:
            require(fields[key]["value"] == row["value"], "Conflicting dimension")
            continue
        fields[key] = row
    require(axes.intersection(fields), "No usable main dimensions")
    # Even a row with no measurements can contradict the declared total.
    cartons = {}
    for key in labels:
        number = re.match(r"carton ([0-9]+)(?: |$)", key)
        if number:
            index = int(number[1])
            require(index > 0 and index not in cartons, "Ambiguous carton number")
            cartons[index] = key
    total = fields.get("number of cartons", {}).get("value")
    if total:
        require(int(total) >= max(cartons, default=0), "Carton count mismatch")
    return list(fields.values()), sum(key in fields for key in cartons.values()), total


def product_details(page, skipped):
    details = []
    for tab in ("Product Details", "Technical Details"):
        if f'data-label="{tab}"' not in page:
            continue
        try:
            rows, _ = table_rows(page, tab, skipped)
        except ValueError:
            skipped.append(f"{tab} (unrecognised table)")
            continue
        for row in rows:
            if plain(row["label"]) != "sku" and row not in details:
                details.append(row)
    return details


def fetch_page(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"earlysettler.com.au"},
                                         timeout=20, max_bytes=6_000_000, expect_json=False)
    require(final == url, "Unexpected product redirect")
    return body.decode("utf-8")


def parse(text, url, today):
    rendered = visible_html(text, prices=True)
    text = visible_html(text, keep_scripts=True)
    require("</html>" in text and "\ufffd" not in text, "Incomplete product page")
    products = []
    for raw in re.findall(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', text, re.S):
        data = json.loads(raw, parse_float=Decimal)
        for obj in data if isinstance(data, list) else [data]:
            if isinstance(obj, dict) and obj.get("@type") == "Product":
                products.append(obj)
    require(len(products) == 1, "Expected one product")
    item = products[0]
    page = re.sub(r"<svg\b[^>]*>.*?</svg>", "", rendered, flags=re.S | re.I)
    title = visible(one(r'<h1 class="product__title h2">([^<]+)</h1>', page))
    sku = visible(one(r'<dt class="product-details__key">SKU</dt>\s*<dd class="product-details__value">([^<]+)</dd>',
                    page))
    offer = item["offers"]
    require(plain(title) and plain(title) == plain(visible(item["name"])) and sku and sku == item["sku"]
            and one(r'rel="canonical"\s+href="([^"]+)"', page) == url and offer["url"] == url,
            "Product or SKU mismatch")
    price_row = one(r'<div class="product__price" data-price>\s*<div class="price[^"]*" '
                    r'data-pay-cents="([0-9]+)">\s*<div class="price__row">(.*?)</div>', page)
    price = one(r'property="og:price:amount"\s+content="([0-9,.]+)"', page)
    amount = price.replace(",", "")
    active = re.sub(r"<(s|strike|del)\b[^>]*>.*?</\1>", "", price_row[1], flags=re.I | re.S)
    require(offer["@type"] == "Offer" and offer["priceCurrency"] == "AUD"
            and one(r'property="og:price:currency"\s+content="([^"]+)"', page) == "AUD"
            and re.fullmatch(r"[0-9]+\.[0-9]{2}", amount) and Decimal(amount) > 0
            and Decimal(str(offer["price"])) == Decimal(amount) == Decimal(price_row[0]) / 100
            and visible(active).endswith("$" + price), "Inconsistent AUD price")
    until = offer.get("priceValidUntil")
    require(until is None or date.fromisoformat(until) >= today, "Expired price metadata")
    regular = re.fullmatch(r"Regular price \$((?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)\.[0-9]{2})"
                           r"(?: Sale price \$[0-9,.]+)?",
                           visible(price_row[1]))
    regular_price = regular[1].replace(",", "") if regular else None
    skipped = []
    rows, count, declared = specifications(page, skipped)
    details = product_details(page, skipped)
    partial = count < int(declared) if declared is not None else None
    note = NOTE
    if skipped:
        note += f" Skipped {len(skipped)} invalid rows or tables: " + ", ".join(skipped)
    if partial:
        note += " Partial carton dimensions. Fewer numbered rows than declared cartons."
    assembly = None
    if "product-assembly__details" in page:
        assembly = visible(one(r'<div class="product-assembly__details-body">(.*?)</div>', page))
        require(assembly, "Missing assembly details")
    return rows, dict(title=title, sku=sku, price_aud=amount, offer_valid_until=until,
                      regular_price_aud=regular_price, details=details,
                      skipped_count=len(skipped), skipped_rows=skipped,
                      assembly_details=assembly, carton_rows=count, declared_cartons=declared,
                      carton_dimensions_partial=partial, total_rows=len(rows),
                      latest_data=None, paging_complete=True, note=note)


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("product", help="Early Settler Australia product URL or handle")
    parser.add_argument("--json", action="store_true")
    url = ROOT
    retry = None

    def metadata():
        return provenance(url, "Early Settler Australia", licence="© Early Settler. All rights reserved.")

    try:
        slug = parser.parse_args(argv).product.strip().removeprefix(ROOT).removesuffix("/")
        if not re.fullmatch("[a-z0-9][a-z0-9-]{0,255}", slug):
            slug = plain(slug).replace(" ", "-")
        if not re.fullmatch("[a-z0-9][a-z0-9-]{0,255}", slug):
            raise InputError("Supply the AU product URL without query parameters or its handle")
        url += slug
        page = fetch_page(url)
        rows, info = parse(page, url, datetime.now(ZoneInfo("Australia/Sydney")).date())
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
    except (ValueError, ArithmeticError, KeyError, TypeError, RecursionError) as exc:
        code, message = 6, f"Cannot verify Early Settler product: {exc}"
    if code:
        doc = error_envelope(code, message, metadata(), retry_after=retry)
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif code:
        print(f"Error: {message} ({url})", file=sys.stderr)
    else:
        meta = doc["meta"]
        print(f"{url} • {meta['retrieved_at']} • {meta['note']}")
        print(f"{meta['title']} • SKU {meta['sku']} • AUD {meta['price_aud']}")
        if meta["regular_price_aud"]:
            print("Regular price AUD", meta["regular_price_aud"])
        for row in meta["details"]:
            print(row["label"], row["value"], sep=" | ")
        print("Offer valid until (metadata):", meta["offer_valid_until"] or "unknown")
        print(f"{len(rows)} rows • {meta['carton_rows']} carton rows • declared cartons:",
              meta["declared_cartons"] or "unknown")
        for row in rows:
            print(row["label"], row["value"], sep=" | ")
        print("Assembly details:", meta["assembly_details"] or "unknown")
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
