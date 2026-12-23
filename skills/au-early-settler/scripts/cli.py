#!/usr/bin/env python3
"""Check an Early Settler Australia furniture product."""
import argparse
import html
import json
import re
import sys
from decimal import Decimal
from datetime import date, datetime
from zoneinfo import ZoneInfo
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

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


def plain(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def one(pattern, text):
    matches = re.findall(pattern, text, re.S)
    require(len(matches) == 1, "Missing or ambiguous product field")
    return matches[0]


def specifications(page):
    table = one(r'data-label="Specs &amp; Dimensions"[^>]*>.*?<dl class="pdp-tabs__table">(.*?)</dl>', page)
    entries = re.findall(r'<dt class="pdp-tabs__key">([^<]+)</dt>\s*<dd class="pdp-tabs__value">([^<]+)</dd>',
                         table)
    require(entries and len(entries) == table.count("<dt") == table.count("<dd")
            == table.count('class="pdp-tabs__row"'), "Incomplete dimensions table")
    fields = {}
    cartons = set()
    for key, raw in entries:
        label, value = plain(key), plain(raw)
        require(label and value, "Empty dimension")
        if label in fields:
            require(fields[label] == value, "Conflicting dimension")
            continue
        fields[label] = value
        number = re.match(r"Carton ([0-9]+) ", label)
        if number:
            index = int(number[1])
            require(index > 0 and index not in cartons, "Ambiguous carton number")
            cartons.add(index)
    require("Height" in fields and "Width" in fields and "Depth" in fields, "Missing main dimensions")
    total = fields.get("Number of cartons")
    if total:
        require(total.isdigit() and int(total) >= max(cartons, default=0), "Carton count mismatch")
    return [dict(label=k, value=v) for k, v in fields.items()], len(cartons), total


def parse(text, url, today):
    require("</html>" in text and "\ufffd" not in text, "Incomplete product page")
    products = []
    for raw in re.findall(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', text, re.S):
        data = json.loads(raw, parse_float=Decimal)
        for obj in data if isinstance(data, list) else [data]:
            if isinstance(obj, dict) and obj.get("@type") == "Product":
                products.append(obj)
    require(len(products) == 1, "Expected one product")
    item = products[0]
    page = re.sub(r"<(script|style|svg)\b[^>]*>.*?</\1>", "", text, flags=re.S | re.I)
    title = plain(one(r'<h1 class="product__title h2">([^<]+)</h1>', page))
    sku = plain(one(r'<dt class="product-details__key">SKU</dt>\s*<dd class="product-details__value">([^<]+)</dd>',
                    page))
    offer = item["offers"]
    require(title and title == plain(item["name"]) and sku and sku == item["sku"]
            and one(r'rel="canonical"\s+href="([^"]+)"', page) == url and offer["url"] == url,
            "Product or SKU mismatch")
    price_row = one(r'<div class="product__price" data-price>\s*<div class="price[^"]*" '
                    r'data-pay-cents="([0-9]+)">\s*<div class="price__row">(.*?)</div>', page)
    price = one(r'property="og:price:amount"\s+content="([0-9,.]+)"', page)
    amount = price.replace(",", "")
    require(offer["@type"] == "Offer" and offer["priceCurrency"] == "AUD"
            and one(r'property="og:price:currency"\s+content="([^"]+)"', page) == "AUD"
            and re.fullmatch(r"[0-9]+\.[0-9]{2}", amount) and Decimal(amount) > 0
            and Decimal(str(offer["price"])) == Decimal(amount) == Decimal(price_row[0]) / 100
            and plain(price_row[1]).endswith("$" + price), "Inconsistent AUD price")
    until = offer.get("priceValidUntil")
    require(until is None or date.fromisoformat(until) >= today, "Expired price metadata")
    rows, count, declared = specifications(page)
    partial = count < int(declared) if declared is not None else None
    note = NOTE
    if partial:
        note += " Partial carton dimensions. Fewer numbered rows than declared cartons."
    assembly = None
    if "product-assembly__details" in page:
        assembly = plain(one(r'<div class="product-assembly__details-body">(.*?)</div>', page))
        require(assembly, "Missing assembly details")
    return rows, dict(title=title, sku=sku, price_aud=amount, offer_valid_until=until,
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
        slug = parser.parse_args(argv).product.removeprefix(ROOT)
        if not re.fullmatch("[a-z0-9][a-z0-9-]{0,255}", slug):
            raise InputError("Supply the AU product URL without query parameters or its handle")
        url += slug
        page = nzfetch.fetch_text(url, allowed_hosts={"earlysettler.com.au"}, timeout=20, max_bytes=6_000_000)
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
        print("Offer valid until (metadata):", meta["offer_valid_until"] or "unknown")
        print(f"{len(rows)} rows • {meta['carton_rows']} carton rows • declared cartons:",
              meta["declared_cartons"] or "unknown")
        for row in rows:
            print(row["label"], row["value"], sep=" | ")
        print("Assembly details:", meta["assembly_details"] or "unknown")
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
