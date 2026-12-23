#!/usr/bin/env python3
"""Read a seed packet and its Australian sowing chart."""
import argparse
import html
import json
import re
import sys
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://www.theseedcollection.com.au/"
MONTHS = "January February March April May June July August September October November December".split()
ZONES = ["Cool", "Temperate", "Sub-Tropical", "Tropical", "Arid"]
NOTE = ("Undated listing. Stock per page metadata, delivery eligibility unknown. "
        "Price validity dates have no stated time zone. Sowing months are the site's ticks by climate zone. "
        "Germination is approximate at the stated soil temperature.")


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


def sowing(page):
    table = one(r'>Best Months to Sow</h5>\s*<table class="table">(.*?)</table>', page)
    rows = re.findall(r'<tr\b[^>]*>(.*?)</tr>', table, re.S)
    require(rows and rows[0].count("<td") == rows[0].count("</td>") == 13 and len(rows) == 6 and table.count("<tr") == 6 and
            re.findall(r'<td title="(\w+)">', rows[0]) == MONTHS, "Changed month headings")
    ticks = {}
    for zone, row in zip(ZONES, rows[1:]):
        cells = re.findall(r'<td\b[^>]*>(.*?)</td>', row, re.S)
        require(len(cells) == 13 and row.count("<td") == 13 and plain(cells[0]) == zone,
                "Incomplete climate zone")
        ticks[zone] = []
        for month, cell in zip(MONTHS, cells[1:]):
            if cell.strip():
                require(cell.strip() == '<i class="fas fa-check"></i>', "Unknown sowing symbol")
                ticks[zone].append(month)
    require(any(ticks.values()), "Empty sowing table")
    return ticks


def amount(text):
    require(isinstance(text, str) and re.fullmatch(r"\d{1,6}(?:\.\d{1,2})?", text) and Decimal(text) > 0,
            "Invalid price")
    return format(Decimal(text), ".2f")


def packets(page, product, url):
    offers = product["offers"]
    if isinstance(offers, dict):
        offers = [offers]
    require(isinstance(offers, list) and offers, "Missing offers")
    indexed = {}
    for offer in offers:
        require(offer["@type"] == "Offer" and offer["url"].lower() == url.lower() and offer["priceCurrency"] == "AUD",
                "Wrong product or currency")
        sku = offer["sku"] if len(offers) > 1 else offer.get("sku", product["sku"])
        require(sku and sku not in indexed, "Missing or duplicate SKU")
        stock = offer["availability"].split("/")[-1]
        require(stock in ("InStock", "OutOfStock", "PreOrder", "SoldOut", "BackOrder"),
                "Unrecognised stock label")
        until = offer["priceValidUntil"]
        require(date.fromisoformat(until) >= datetime.now(timezone.utc).date(), "Expired offer")
        indexed[sku] = dict(sku=sku, price_aud=amount(offer["price"]), availability=stock,
                            price_valid_until=until)
    labels = re.findall(r'<label class="_itmspec_listitm [^>]+>(.*?)</label>', page, re.S)
    require(len(labels) == page.count('data-variation='), "Changed option markup")
    options = []
    for label in labels:
        sku = one(r'data-variation="([^"]+)"', label)
        size = plain(one(r'<span class="val">(.*?)</span>', label))
        price = one(r'data-price="[^"]+">\s*\$([\d.]+)\s*</span>', label)
        options.append((sku, size, price))
    if not labels and 'class="itm_mlp"' in page:
        # A single packet can have quantity discounts. Match only the 1+ offer.
        size = plain(one(r'<label class="itm_mlp">\s*<span class="val">([^<]+)</span>', page))
        tiers = re.findall(r'<label class="prod-mlp [^"]*">(.*?)</label>', page, re.S)
        each = [tier for tier in tiers if 'data-minqty="1"' in tier]
        require(len(each) == 1, "Missing or ambiguous single-packet price")
        sku = one(r'data-sku="([^"]+)"', each[0])
        price = one(r'data-price="[^"]+">\s*\$([\d.]+)\s*</span>', each[0])
        require(sku == product["sku"], "Packet SKU mismatch")
        options.append((sku, size, price))
    elif not labels:
        size = plain(one(r'<span class="info">(.*?)</span>', page))
        price = one(r'<div class="productprice [^>]+>\s*\$([\d.]+)', page)
        options.append((product["sku"], size, price))
    rows = []
    for sku, size, price in options:
        row = indexed.pop(sku)
        require(size and "seed" in size.lower() and amount(price) == row["price_aud"],
                "Unverified seed packet or price conflict")
        rows.append(dict(row, packet=size))
    require(not indexed, "Unmatched offers")
    state, label_text = one(r'<span\s+content="https?://schema.org/([A-Za-z]+)" class="label [^"]+">(.*?)</span>', page)
    selected = [i for i, label in enumerate(labels) if re.search(r'\bchecked\s*>', label)]
    require(not labels or len(selected) == 1, "Unknown default option")
    default = selected[0] if labels else 0
    displayed = plain(label_text)
    require(rows[default]["availability"] == state and
            re.sub(r"[ -]", "", displayed.casefold()) == state.casefold(), "Stock conflict")
    for index, row in enumerate(rows):
        row["displayed_stock"] = displayed if index == default else None
    return rows


def parse(page, url):
    canonical = one(r'<link rel="canonical" href="([^"]+)"', page)
    require("</html>" in page and canonical.lower() == url.lower(),
            "Truncated or redirected page")
    blocks = re.findall(r'<script[^>]+ld\+json[^>]*>(.*?)</script>', page, re.S)
    products = [json.loads(b) for b in blocks if re.search(r'"@type":\s*"Product"', b)]
    require(len(products) == 1, "Expected a single product")
    product = products[0]
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    name = plain(one(r'<h1\s+aria-label="Product Name">(.*?)</h1>', page))
    require(name and name == html.unescape(product["name"]) and
            product["sku"] == one(r'<small>Product code: ([^<]+)</small>', page), "Product mismatch")
    guide = {}
    for label in ("Sowing Depth", "Germination"):
        value = plain(one(r"<th>" + label + r"</th>\s*<td>(.*?)</td>", page))
        require(value, "Empty growing guide")
        guide[label] = value
    panel = one(r'<h1\s+aria-label="Product Name">.*?</h1>(.*?)<small>Product code:', page)
    rows = packets(panel, product, canonical)
    return rows, dict(source_url=canonical, name=name, product_code=product["sku"], sowing_months=sowing(page), guide=guide,
                      total_packets=len(rows), paging_complete=True, latest_data=None, note=NOTE)


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("branch", help="Seed product slug or full product link")
    parser.add_argument("--json", action="store_true")
    url = ROOT
    retry = None

    def metadata():
        return provenance(url, "The Seed Collection Pty Ltd", licence="Site terms restrict reproduction.")

    try:
        slug = parser.parse_args(argv).branch.removeprefix(ROOT)
        if len(slug) > 120 or not re.fullmatch("[A-Za-z0-9][A-Za-z0-9~-]{0,118}-[A-Za-z0-9~]+", slug):
            raise InputError("Supply the seed product slug or link")
        url += slug
        page = nzfetch.fetch_text(url, allowed_hosts={"www.theseedcollection.com.au"}, timeout=14, max_bytes=1_000_000)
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
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError) as exc:
        code, message = 6, f"Cannot verify seed product: {exc}"
    if code:
        doc = error_envelope(code, message, metadata(), retry_after=retry)
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif code:
        print(f"Error: {message} ({url})", file=sys.stderr)
    else:
        meta = doc["meta"]
        print(f"{meta['source_url']} • {meta['retrieved_at']} • {NOTE}")
        print(meta["name"], meta["product_code"], len(rows), "pack options")
        for row in rows:
            print(row["sku"], row["packet"], "AUD", row["price_aud"], row["availability"],
                  "price valid until", row["price_valid_until"],
                  row["displayed_stock"] or "metadata only")
        for label, value in meta["guide"].items():
            print(label, value)
        for zone, months in meta["sowing_months"].items():
            print(zone, ", ".join(months) or "no ticks shown")
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
