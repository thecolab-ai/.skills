#!/usr/bin/env python3
"""Find Sound Division NZ products and check their store stock and volume prices."""
import argparse
from collections import Counter
from decimal import Decimal
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qsl, urlencode, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import provenance, result_envelope, error_envelope

HOST = "surplustronics.co.nz"
BASE = "https://" + HOST
HANDLE = r"[1-9][0-9]{0,8}-[a-z0-9-]{1,200}"
AMOUNT = r"\$((?:[0-9]{1,3}(?:,[0-9]{3})*|[0-9]+)\.[0-9]{2})"
SIZE = 24
NOTE = "Update times unknown. Store labels do not guarantee quantity or pickup."


class Invalid(ValueError):
    def __init__(self, message, **details):
        super().__init__(message)
        self.details = details


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def read_source(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts=[HOST], timeout=15, max_bytes=1500000, expect_json=False)
    requested, landed = urlsplit(url), urlsplit(final)
    if (landed.scheme != "https" or landed.netloc.lower() not in (requested.netloc, requested.netloc + ":443")
            or landed.path not in (requested.path, requested.path + "/")
            or sorted(parse_qsl(landed.query, keep_blank_values=True, errors="strict"))
            != sorted(parse_qsl(requested.query, keep_blank_values=True, errors="strict"))):
        raise ValueError("Unexpected destination or changed request parameters")
    return body.decode("utf-8", "replace")


def clean(text):
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", text)).split())


def one(pattern, text):
    hit, = re.findall(pattern, text, re.S)
    return hit


def withdrawn(text):
    return re.search(r'<(?:s|strike|del)\b|line-through|\bhidden\b|display\s*:\s*none', text, re.I)


def plain(text):
    """Compare codes locally, preserving the query sent to the shop."""
    text = re.sub("[\"'\x60\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return re.sub(r"[\s\-\u2010-\u2015\u2212]", "", text.casefold())


def listing_prices(after_link):
    # Savings badges above the name also contain dollar amounts.
    prices = re.match(
        r'\s*<div class="flex items-end justify-between mt-auto pt-2">\s*<div>\s*'
        r'<span class="text-lg font-bold text-gray-900 dark:text-white">' + AMOUNT + r'</span>\s*'
        r'(?:<span class="text-xs text-gray-500 dark:text-gray-400 line-through ml-1">'
        + AMOUNT + r'</span>\s*)?</div>', after_link)
    if not prices:
        return None, None
    current = prices[1].replace(",", "")
    regular = prices[2].replace(",", "") if prices[2] else None
    if Decimal(current) <= 0 or (regular and Decimal(regular) <= Decimal(current)):
        return None, None
    return current, regular


def search(page, term, number):
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b[^>]*>.*?</\1>", "", page, flags=re.I | re.S)
    heading = clean(one(r"<h1\b[^>]*>(.*?)</h1>", page))
    hit = re.fullmatch(r"Results for ‘(.+)’ \(([0-9]+) products?\)", heading)
    if not hit or hit[1].casefold() != term.casefold():
        raise ValueError("Unexpected search heading")
    total = int(hit[2])
    expected = min(SIZE, total - (number - 1) * SIZE)
    # Keep the opening tag so a hidden card cannot supply a price or SKU.
    blocks = re.split(r'(?=<div\b[^>]*\bcard-lift">)', page)[1:]
    if total == 0:
        main = one(r"<main\b[^>]*>(.*?)</main>", page)
        echo = clean(one(r"<p\b[^>]*>No results found for (.*?)</p>", main))
        # Search words such as "error" may occur in both echoes.
        rest = re.sub(r"<h1\b[^>]*>.*?</h1>|<p\b[^>]*>No results found for .*?</p>", "", main, flags=re.S)
        if (echo.casefold() != f"‘{term}’".casefold() or "<h1" not in main or blocks
                or re.search(r"""rel\s*=\s*['"]?(?:next|prev)\b""", page, re.I)
                or re.search(r"unavailable|unable to load|under maintenance|\berror\b|\bnext\b|[?&;](?:page|pgnum)=\d|"
                             r"/products/|font-mono|aria-current", rest, re.I)):
            raise ValueError("Conflicting search results")
        if number > 1:
            raise Invalid("Page outside search results")
        return [], dict(total=0, page=1, next_page=None, paging_complete=True), []
    if not blocks and "No results found for" in page:
        if expected > 0 and number == 1:
            raise ValueError("Missing products on first page")
        warning = ". Access is incomplete because the reported total implies more results" if expected > 0 else ""
        raise Invalid(f"No results on page {number} ({total} products reported){warning}",
                      total=total, page=number, returned=0, paging_complete=False, partial=expected > 0)
    active = re.findall(r'aria-current="page">(\d+)</span>', page)
    more = number * SIZE < total
    if (expected <= 0 or len(blocks) > expected or active != ([str(number)] if total > SIZE else [])
            or more != ('aria-label="Next' in page)):
        raise ValueError("Inconsistent product counts or page navigation")
    candidates, skipped = [], []
    query = plain(term)
    for pos, part in enumerate(blocks, 1):
        block, end, after_link = part.partition("</a>")
        label = f"card {pos}"
        try:
            handle = one(r'href="/products/(' + HANDLE + ')"', block)
            label += " " + handle
            # A hidden fragment can turn a partial code into a false match.
            # Decorative images and overflow-hidden do not hide the card text.
            visible = StoreMarkup()
            visible.feed(block)
            visible.close()
            if visible.inactive_text or re.search(r'<[^>]*\bline-through\b', block, re.I):
                raise ValueError
            name = clean(one(r'<p class="[^"]*line-clamp-2 leading-snug">(.*?)</p>', block))
            sku = clean(one(r'<p class="[^"]*font-mono">(.*?)</p>', block))
            sizes = re.findall(r'<p data-testid="product-size"[^>]*>(.*?)</p>', block, re.S)
            if not name or not sku or not end or len(sizes) > 1 or "\ufffd" in block:
                raise ValueError
            current, regular = listing_prices(after_link)
            candidates.append((label, dict(name=name, sku=sku, detail=clean(sizes[0]) if sizes else None,
                                            sku_matches_query=bool(query) and plain(sku) == query,
                                            price_nzd_incl_gst=current, regular_price_nzd_incl_gst=regular,
                                            handle=handle, url=BASE + "/products/" + handle)))
        except ValueError:
            skipped.append(label)
    ids = Counter(r["handle"].split("-")[0] for _, r in candidates)
    rows = []
    for label, item in candidates:
        if ids[item["handle"].split("-")[0]] != 1:
            skipped.append("duplicate " + label)
        else:
            if item["price_nzd_incl_gst"] is None:
                skipped.append(label + " price")
            rows.append(item)
    skipped.extend(f"missing card {i+1} on page {number}" for i in range(expected - len(blocks)))
    if not rows:
        raise ValueError("No verifiable catalogue entries")
    return rows, dict(total=total, page=number, next_page=number + 1 if more else None,
                      paging_complete=not more and not skipped), skipped


class StoreMarkup(HTMLParser):
    """Keep row boundaries while excluding inactive labels and values."""

    def __init__(self):
        super().__init__()
        self.parts = []
        self.inactive = []
        self.inactive_text = False

    def handle_starttag(self, tag, attrs):
        if tag in ("area", "base", "br", "col", "embed", "hr", "img", "input", "link",
                   "meta", "param", "source", "track", "wbr"):
            return
        fields = dict(attrs)
        if (self.inactive or tag in ("script", "template", "style", "noscript", "s", "del", "strike")
                or "hidden" in fields or "hidden" in (fields.get("class") or "").split()
                or withdrawn(fields.get("style") or "")):
            self.inactive.append(tag)
        else:
            self.parts.append(self.get_starttag_text())

    def handle_endtag(self, tag):
        if self.inactive:
            if self.inactive[-1] == tag:
                self.inactive.pop()
        else:
            self.parts.append(f"</{tag}>")

    def handle_data(self, data):
        if not self.inactive:
            self.parts.append(html.escape(data))
        elif data.strip():
            self.inactive_text = True


def check_price(markup, first_price, offer_price):
    heading = one(r'<div data-testid="product-price"[^>]*>\s*<div\b[^>]*>(.*?)</div>', markup)
    prices = re.fullmatch(
        r'\s*<span\b([^>]*)>' + AMOUNT + r'</span>\s*'
        r'(?:<span class="[^"]*\bline-through\b[^"]*">' + AMOUNT + r'</span>\s*)?', heading)
    if not prices or withdrawn(prices[1]) or Decimal(prices[2].replace(",", "")) != first_price:
        raise ValueError("Buy 1+ does not match the displayed price")
    # On sale, JSON-LD can retain the crossed-out regular price.
    if offer_price != first_price and (not prices[3] or offer_price <= first_price
                                       or Decimal(prices[3].replace(",", "")) != offer_price):
        raise ValueError("Conflicting offer price")


def product(page, url):
    raw = one(r'<script type="application/ld\+json">(.*?)</script>', page)
    item = json.loads(raw, parse_float=Decimal)
    offer, = item["offers"]
    if (item["@type"] != "Product" or offer["@type"] != "Offer" or offer["url"] != url
            or offer["priceCurrency"] != "NZD" or offer["eligibleRegion"] != "NZ"
            or not item["name"].strip() or not item["sku"].strip()
            or "\ufffd" in item["name"] + item["sku"] or "priceValidUntil" in offer):
        raise ValueError("Unexpected product or offer")
    skipped, tiers = [], []
    section = r"Volume Pricing</p>(.*?)</div>\s*</div>\s*</div>\s*<div data-controller="
    marker = '<div class="flex items-center justify-between text-sm'
    volume = one(section, page)
    # Retain row positions even when a whole tier is hidden by a parent.
    blocks = volume.split(marker)
    numbered = blocks[0] + "".join(f'<div data-tier="{i}" class="flex items-center justify-between text-sm' + block
                                   for i, block in enumerate(blocks[1:], 1))
    visible = StoreMarkup()
    visible.feed(page.replace(volume, numbered, 1))
    visible.close()
    store_markup = "".join(visible.parts)
    displayed = one(section, store_markup)
    for index in range(1, len(blocks)):
        block = displayed.partition(f'<div data-tier="{index}"')[2].partition("</div>")[0]
        price = re.fullmatch(r'Buy ([1-9][0-9]*)\+ \$([0-9,]+\.[0-9]{2}) \(incl\. GST\)', clean("<div" + block))
        if (not price or withdrawn(block) or not re.fullmatch(r"\d{1,3}(?:,\d{3})*|\d+", price[2][:-3])
                or Decimal(price[2].replace(",", "")) <= 0):
            skipped.append(f"price row {index}")
            continue
        tiers.append(dict(buy_from=int(price[1]), price_nzd_incl_gst=price[2].replace(",", "")))
    for i in range(len(blocks) - 1, max(volume.count("tabular-nums"), volume.count("Buy "))):
        skipped.append(f"unrecognised price row {i + 1}")
    counts = Counter(t["buy_from"] for t in tiers)
    for quantity, count in counts.items():
        if count > 1:
            skipped.extend([f"duplicate Buy {quantity}+"] * count)
    tiers = [t for t in tiers if counts[t["buy_from"]] == 1]
    if not tiers or tiers[0]["buy_from"] != 1 or type(offer["price"]) not in (int, Decimal):
        raise ValueError("Missing or conflicting quantity prices")
    check_price(store_markup, Decimal(tiers[0]["price_nzd_incl_gst"]), offer["price"])
    stock = {}
    for store in ("Henderson", "Albany"):
        try:
            block = one(r'(<div\b[^>]*>\s*<span [^>]*>' + store
                        + r'</span>\s*<span [^>]*>[^<]+</span>\s*</div>)', store_markup)
            value = clean(block.split("</span>", 1)[1])
            if not value or withdrawn(block) or "\ufffd" in value:
                raise ValueError
            stock[store] = value
        except ValueError:
            stock[store] = None
            skipped.append(store)
    row = dict(name=item["name"], sku=item["sku"], url=url, volume_prices=tiers, store_stock=stock)
    return [row], dict(total=1, paging_complete=True), skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True)
    listing = sub.add_parser("search", allow_abbrev=False)
    listing.add_argument("keyword")
    listing.add_argument("--page", type=int, default=1)
    detail = sub.add_parser("product", allow_abbrev=False)
    detail.add_argument("handle")
    for command in (listing, detail):
        command.add_argument("--json", action="store_true")
    url = BASE + "/"

    def meta():
        return provenance(url, "Sound Division NZ", licence="© Sound Division. All rights reserved.")

    try:
        args = parser.parse_args(argv)
        if args.command == "search":
            term = " ".join(args.keyword.split())
            if not 1 <= len(term) <= 100 or not 1 <= args.page <= 9999:
                raise Invalid("Enter 1–100 characters and a page from 1 to 9999")
            url += "search?" + urlencode(dict(q=term, page=args.page))
        else:
            if not re.fullmatch(HANDLE, args.handle):
                raise Invalid("Use the product handle from search")
            url += "products/" + args.handle
        page = read_source(url)
        if "</html>" not in page or "Prices include GST" not in page:
            raise ValueError("Incomplete page or changed GST basis")
        if args.command == "search":
            rows, info, skipped = search(page, term, args.page)
        else:
            rows, info, skipped = product(page, url)
        return result_envelope(rows, dict(meta(), **info, returned=len(rows), partial=bool(skipped),
                               skipped_count=len(skipped), skipped=skipped, updated_at=None, note=NOTE if rows else "No products listed. Availability unknown. " + NOTE))
    except Invalid as exc:
        return error_envelope(2, str(exc), dict(meta(), **exc.details))
    except nzfetch.FetchError as exc:
        if args.command == "product" and exc.status == 404 and not exc.limited:
            return error_envelope(2, "Product not found", meta())
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), meta(), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Could not verify Sound Division listing ({exc})", meta())


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(m["returned"], "of", m["total"], "products.", m["note"])
        if "page" in m:
            print("Page", m["page"], "• Next", m["next_page"] or "none")
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        for r in data["results"]:
            print(" • ".join(x for x in (r["sku"], r["name"], r.get("detail"), r["url"]) if x))
            if "handle" in r:
                if r["sku_matches_query"]:
                    print("  SKU matches the normalised query")
                if r["price_nzd_incl_gst"]:
                    regular = r["regular_price_nzd_incl_gst"]
                    print("  NZD", r["price_nzd_incl_gst"], "incl GST" + (f", regular NZD {regular}" if regular else ""))
                print("  Handle", r["handle"])
            else:
                for t in r["volume_prices"]:
                    print("  Buy", str(t["buy_from"]) + "+", "NZD", t["price_nzd_incl_gst"], "incl GST")
                for store, status in r["store_stock"].items():
                    print(" ", store, status or "unknown")
        print(m["source_url"], "retrieved", m["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
