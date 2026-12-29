#!/usr/bin/env python3
"""Read a seed packet and its Australian sowing chart."""
import argparse
import html
import json
import re
import sys
import unicodedata
from datetime import date, datetime, timezone
from decimal import Decimal
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import unquote

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

ROOT = "https://www.theseedcollection.com.au/"
MONTHS = "January February March April May June July August September October November December".split()
ZONES = ["Cool", "Temperate", "Sub-Tropical", "Tropical", "Arid"]
NOTE = ("Undated listing. Stock per page metadata, delivery eligibility unknown. "
        "Price validity dates have no stated time zone. Sowing months are the site's ticks by climate zone. "
        "Germination is approximate at the stated soil temperature.")


# Catch both rel tokens and numbered continuations of the current URL.
NEXT_LINK = re.compile(
    r"""\srel\s*=\s*(?:["'](?:[^"'>]*\s)?)?next(?=[\s"'/>])"""
    r"""|\shref\s*=\s*["']?\?paged?=(?:[2-9]|[1-9]\d+)\b""", re.I)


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
    charts = re.findall(r'>Best Months to (?:Sow|Plant)</h5>\s*<table class="table">(.*?)</table>', page, re.S)
    require(len(charts) == 1, "Missing or ambiguous five-zone sowing chart")
    table = charts[0]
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


def check_stock(state, displayed):
    label = re.sub(r"[ -]", "", displayed.casefold())
    require(label == state.casefold() or (state == "OutOfStock" and label == "soldout"), "Stock conflict")


def packet(offer, url, sku, size, price, marker, selected_state):
    require(offer["@type"] == "Offer" and offer["url"].lower() == url.lower() and offer["priceCurrency"] == "AUD",
            "Wrong product or currency")
    stock = offer["availability"].split("/")[-1]
    require(stock in ("InStock", "OutOfStock", "PreOrder", "SoldOut", "BackOrder"),
            "Unrecognised stock label")
    until = offer["priceValidUntil"]
    require(date.fromisoformat(until) >= datetime.now(timezone.utc).date(), "Expired offer")
    require("seed" in size.lower() and amount(price) == amount(offer["price"]), "Unverified seed packet or price conflict")
    if marker is not None:
        check_stock(stock, marker)
    if selected_state:
        state, displayed = selected_state
        require(stock == state, "Stock conflict")
        check_stock(state, displayed)
        marker = displayed
    return dict(sku=sku, price_aud=amount(price), availability=stock, price_valid_until=until,
                packet=size, displayed_stock=marker)


def single_option(page, sku):
    if 'class="itm_mlp"' in page:
        # A single packet can have quantity discounts. Match only the 1+ offer.
        size = plain(one(r'<label class="itm_mlp">\s*<span class="val">([^<]+)</span>', page))
        tiers = re.findall(r'<label class="prod-mlp [^"]*">(.*?)</label>', page, re.S)
        each = [tier for tier in tiers if 'data-minqty="1"' in tier]
        require(len(each) == 1, "Missing or ambiguous single-packet price")
        packet_sku = one(r'data-sku="([^"]+)"', each[0])
        price = one(r'data-price="[^"]+">\s*\$([\d.]+)\s*</span>', each[0])
        require(packet_sku == sku, "Packet SKU mismatch")
    else:
        size = plain(one(r'<span class="info">(.*?)</span>', page))
        price = one(r'<div class="productprice [^>]+>\s*\$([\d.]+)', page)
    return size, price


def packets(page, product, url, name):
    offers = product["offers"]
    if isinstance(offers, dict):
        offers = [offers]
    require(isinstance(offers, list) and offers, "Missing offers")
    indexed = {}
    unlinked = []
    for pos, offer in enumerate(offers, 1):
        if not isinstance(offer, dict):
            unlinked.append(f"offer {pos}")
            continue
        sku = offer.get("sku", product["sku"] if len(offers) == 1 else None)
        if not isinstance(sku, str) or not sku:
            unlinked.append(f"offer {pos}")
            continue
        indexed.setdefault(sku, []).append(offer)
    labels = re.findall(r'<label class="_itmspec_listitm [^>]+>(.*?)</label>', page, re.S)
    require(sum(label.count('data-variation=') for label in labels) == page.count('data-variation='),
            "Changed option markup")
    state, label_text = one(r'<span\s+content="https?://schema.org/([A-Za-z]+)" class="label [^"]+">(.*?)</span>', page)
    selected = [i for i, label in enumerate(labels) if re.search(r'\bchecked\s*>', label)]
    require(not labels or len(selected) == 1, "Unknown default option")
    default = selected[0] if labels else 0
    displayed = plain(label_text)
    base = " ".join(html.unescape(product["name"]).split())
    if name != base:
        selected_sku = one(r'data-variation="([^"]+)"', labels[default]) if labels else product["sku"]
        current, = indexed[selected_sku]
        selected_name = " ".join(html.unescape(current.get("name", "")).split())
        require(base and name.startswith(base + " ") and name == selected_name, "Product name mismatch")

    rows, skipped, skus = [], [], []
    for label in labels:
        keys = re.findall(r'data-variation="([^"]+)"', label)
        skus.append(keys[0] if len(keys) == 1 else None)
    if not labels:
        skus.append(product["sku"])
    for index, sku in enumerate(skus):
        try:
            require(skus.count(sku) == 1, "Duplicate packet")
            offer, = indexed[sku]
            marker = None
            if labels:
                label = labels[index]
                value = one(r'<span class="val">(.*?)</span>', label)
                require('data-price=' not in value and 'class="var-status"' not in value,
                        "Overlapping packet fields")
                size = plain(value)
                price = one(r'data-price="[^"]+">\s*\$([\d.]+)\s*</span>', label)
                if 'class="var-status"' in label:
                    marker = plain(one(r'<span class="var-status">(.*?)</span>', label))
            else:
                size, price = single_option(page, sku)
            selected_state = (state, displayed) if index == default else None
            rows.append(packet(offer, url, sku, size, price, marker, selected_state))
        except (ValueError, KeyError, TypeError, AttributeError):
            skipped.append(sku or f"packet {index + 1}")
    # Count the displayed packet options once. An unmatched metadata record
    # might describe a skipped option and cannot establish another packet.
    unlinked.extend(sku for sku in indexed if sku not in skus)
    require(rows, "No verified seed packets")
    return rows, skipped, unlinked


def parse(page, url):
    page = visible_html(page, keep_scripts=True, prices=True)
    canonical = html.unescape(one(r'<link rel="canonical" href="([^"]+)"', page))
    require(not NEXT_LINK.search(page) and "</html>" in page and canonical.lower() == url.lower(),
            "Truncated or redirected page")
    blocks = re.findall(r'<script[^>]+ld\+json[^>]*>(.*?)</script>', page, re.S)
    products = [json.loads(b) for b in blocks if re.search(r'"@type":\s*"Product"', b)]
    require(len(products) == 1, "Expected a single product")
    product = products[0]
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    name = plain(one(r'<h1\s+aria-label="Product Name">(.*?)</h1>', page))
    require(name and product["sku"] == one(r'<small>Product code: ([^<]+)</small>', page), "Product mismatch")
    guide = {}
    # A missing closing cell must not pull in the next row's label or value.
    cell = r"</th>\s*<td>((?:(?!</?t[rdh]\b).)*?)</td>"
    for label in ("Sowing Depth", "Germination"):
        value = plain(one(r"<th>" + label + cell, page))
        require(value, "Empty growing guide")
        guide[label] = value
    panel = one(r'<h1\s+aria-label="Product Name">.*?</h1>(.*?)<small>Product code:', page)
    for label in ("Row Spacing", "Plant Spacing", "Plant Height", "Days Until Maturity"):
        values = re.findall(r"<th>" + label + cell, page, re.S)
        if len(values) == 1 and plain(values[0]):
            guide[label] = plain(values[0])
    density = re.findall(r"<small>Seeds per gram: ([\d,]+)</small>", panel)
    if len(density) == 1:
        guide["Seeds per gram"] = density[0]
    rows, skipped, unlinked = packets(panel, product, canonical, name)
    return rows, dict(source_url=canonical, name=name, product_code=product["sku"], sowing_months=sowing(page), guide=guide,
                      total_packets=len(rows) + len(skipped), returned=len(rows), partial=bool(skipped or unlinked),
                      unmatched_offers=unlinked,
                      skipped=skipped, skipped_count=len(skipped), paging_complete=True, latest_data=None, note=NOTE)


def same_product(final, url):
    return unquote(final.split("#", 1)[0]).removesuffix("/").lower() == url.lower()


def missing_product(exc, url):
    reply = exc.__cause__
    if not isinstance(reply, HTTPError) or not same_product(reply.geturl(), url):
        return False
    try:
        page = nzfetch.error_reply(exc, max_bytes=1_000_000)
    except (OSError, HTTPException):
        return False
    page = re.sub(rb"<!--.*?-->|<(script|style|template)\b[^>]*>.*?</\1>", b"", page, flags=re.I | re.S)
    headings = re.findall(rb"<h1\b[^>]*>.*?</h1>", page, re.I | re.S)
    return (headings == [b'<h1>Oops, Page Not Found <i class="far fa-frown-open"></i></h1>']
            and page.count(b"</html>") == 1)


def fetch(url):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"www.theseedcollection.com.au"},
                                        timeout=14, max_bytes=1_000_000)
    if not same_product(final, url):
        raise ValueError("Redirected away from the requested page")
    return raw.decode("utf-8", "replace")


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
        # Keep punctuation that identifies a URL, including apostrophes and trailing hyphens.
        slug = re.sub("[\u2010-\u2015\u2212]", "-", slug.strip())
        slug = re.sub("[\u02bc\u2018\u2019\uff07]", "'", slug)
        slug = "".join(c for c in unicodedata.normalize("NFD", slug) if not unicodedata.combining(c))
        if not slug or len(slug) > 120 or ".." in slug or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9~_'.&-]*", slug):
            raise InputError("Supply the seed product slug or link")
        url += slug
        page = fetch(url)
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
            if missing_product(exc, url):
                code, message = 2, "Product not found (HTTP 404)"
            else:
                code, message = 6, "Cannot verify the product page for this HTTP 404"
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
        if meta["partial"]:
            print("Partial. Skipped", meta["skipped_count"], *meta["skipped"])
            if meta["unmatched_offers"]:
                print("Unmatched offers", *meta["unmatched_offers"])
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
