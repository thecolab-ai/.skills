#!/usr/bin/env python3
"""Browse a Wildfire camping category or check an item on that page."""
import argparse
from datetime import date, datetime
from decimal import Decimal
from html import unescape
import json
from pathlib import Path
import re
import sys
import time
import unicodedata
from urllib.parse import parse_qs, urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from source_markup import visible_html

HOST = "www.wildfiresports.com.au"
ROOT = "https://" + HOST + "/"
OWNER = "Wildfire Sports & Trek"
PAGES = {"tents": "tents-hammocks", "bags": "sleeping-bags-blankets", "mats": "sleeping-mats"}
SIZE = 24
HANDLE = r"[a-z0-9][a-z0-9-]+(?:~[0-9]+)?"
NOTE = ("One category page. Update date unknown. A missing sold-out badge does not confirm stock. "
        "Specifications are for the initial page selection. Local stock, shipping and suitability unknown.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def same_page(url, other):
    requested, actual = urlsplit(url), urlsplit(other)
    return (actual.scheme == "https" and actual.hostname == HOST and actual.port in (None, 443)
            and actual.path.removesuffix("/") == requested.path.removesuffix("/")
            and parse_qs(actual.query, keep_blank_values=True) == parse_qs(requested.query, keep_blank_values=True))


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    if not same_page(url, final):
        raise ValueError("Redirect changed the requested page or parameters")
    return body.decode("utf-8", "replace")


def fetch(url):
    page = fetch_text(url, allowed_hosts=[HOST], max_bytes=2_000_000, timeout=15)
    if "</html>" not in page:
        raise ValueError("Incomplete page")
    return page


def clean(text):
    text = text.replace("<sup>2</sup>", "²").replace("<sup>3</sup>", "³")
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", text)).split())


def title_key(text):
    # Fold typography for comparison only. Keep the sign of a bag rating.
    text = re.sub(r"(?:−|(?<!\w)[-‐-―])\s*(?=\d)", " minus ", text)
    text = re.sub(r"""["'`´ʻʼ‘-‟′-‶＇]""", "", text)
    text = "".join(c for c in unicodedata.normalize("NFKD", text)
                   if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-‐-―−]", " ", text).casefold().split())


def title_matches(card, full):
    return title_key(card) in (title_key(full), title_key(full[:76]))


def from_price(card):
    if card.count('id="convert"') != 1:
        return None
    # The badge and size wrapper may precede the amount. Stay inside this
    # price block and stop before the struck-through RRP.
    pair = re.search(r'\bFROM\s*<div class="price"[^>]*>\s*'
                     r'(?:<span class="badge badge-danger">SOLD OUT</span>\s*)?'
                     r'(?:<span class="h3">\s*)?'
                     r'<span id="convert" amount=\s*"([0-9]+(?:\.[0-9]{1,2})?)"[^>]*>'
                     r'\s*\$([0-9]+(?:,[0-9]{3})*\.[0-9]{2})\s*</span>', card)
    if pair and not re.search(r'\shidden\b|display\s*:\s*none|visibility\s*:\s*hidden|line-through',
                              pair[0], re.I):
        shown = pair[2].replace(",", "")
        if Decimal(shown) == Decimal(pair[1]) > 0:
            return shown
    return None


def listing(page, base, number):
    page = visible_html(page, prices=True)
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b[^>]*>.*?</\1>", "", page, flags=re.I | re.S)
    totals = re.findall(r"<strong>([0-9]+)</strong>\s+Products&nbsp;Found", page)
    if not totals and "<p>This category is empty!" in page:
        canonical = re.findall(r'<link rel="canonical" href="([^"]+)"', page)
        titles = {"tents-hammocks": "Camping Tents & Hammocks", "sleeping-bags-blankets": "Sleeping Bags & Blankets",
                  "sleeping-mats": "Sleeping Mats"}
        panel = re.search(
            r'<div class="page-header">\s*<h1[^>]*>([^<]+)</h1>\s*(?:<div>\s*</div>\s*)?</div>\s*'
            r'<div class="row">\s*<div class="col-12">\s*<p>This category is empty! Please try another category '
            r'or use our search function to find what you are looking for\. If you require further assistance '
            r'please contact us\.</p>\s*</div>\s*</div>', page)
        title = titles.get(base.rstrip("/").split("/")[-1])
        if ("\ufffd" in page or len(canonical) != 1 or not same_page(base, canonical[0]) or not panel or clean(panel[1]) != title
                or page.count("This category is empty!") != 1
                or re.search(r"unavailable|unable to load|\berror\b|\bnext\b|[?&;](?:page|pgnum)=\d|<article|Product thumbnail|stretched-link|Products&nbsp;Found", page, re.I)):
            raise ValueError("Inconsistent empty category")
        if number > 1:
            raise Invalid(f"Page {number} is empty. Check page 1 for the current page count.")
        return {}, 0, 0, []
    if len(totals) != 1:
        raise ValueError("Missing or ambiguous product count")
    total = int(totals[0])
    pages = (total + SIZE - 1) // SIZE
    if not pages:
        raise ValueError("Empty camping category")
    if number > pages:
        raise Invalid(f"Choose page 1 through {pages}")
    current = re.findall(r'href="([^"]+)" aria-label="Current page">([0-9]+)</a>', page)
    path = base.removeprefix(ROOT[:-1])
    if set(current) != {(f"{path}?pgnum={number}#top", str(number))}:
        raise ValueError("Unexpected category or current page")
    links = set(int(p) for p in re.findall(re.escape(path) + r"\?pgnum=([0-9]+)#top", page))
    if pages > 20 or links != set(range(1, pages + 1)):
        raise ValueError("Inconsistent page count")
    cards = re.findall(r'<article[^>]*aria-label="Product thumbnail">(.*?)</article>', page, re.S)
    if len(cards) != min(SIZE, total - (number - 1) * SIZE) or len(cards) != page.count('aria-label="Product thumbnail"'):
        raise ValueError("Missing or unexpected product cards")
    rows = {}
    skipped = []
    for position, card in enumerate(cards, 1):
        links = re.findall(r'<a href="([^"]+)"([^>]*)class="text-dark stretched-link">(.*?)</a>', card, re.S)
        if len(links) != 1 or not links[0][0].startswith(ROOT):
            skipped.append(f"card {position}")
            continue
        url, attrs, name = links[0]
        handle = url.removeprefix(ROOT)
        if not re.fullmatch(HANDLE, handle):
            skipped.append(f"card {position}")
            continue
        short = clean(name)
        labels = re.findall(r'\stitle="([^"]*)"', attrs)
        title = clean(labels[0]) if labels else short
        if ("\ufffd" in card or len(labels) > 1 or not title_key(short) or not title_matches(short, title)
                or handle in rows):
            skipped.append(handle)
            continue
        rows[handle] = dict(handle=handle, url=url, title=title, sold_out_badge="SOLD OUT" in clean(card),
                            from_price_aud=from_price(card))
    return rows, total, pages, skipped


def offer(page, product, row, today):
    if product["@type"] == "ProductGroup" and product.get("hasVariant") and product["url"] == row["url"]:
        return None
    data = product["offers"]
    # Wildfire sometimes omits the leading zero on the day, e.g. 2027-01-3.
    expiry = date.fromisoformat(re.sub(r"^([0-9]{4}-[0-9]{2}-)([1-9])$", r"\g<1>0\2", data["priceValidUntil"]))
    if (product["@type"] != "Product" or data["@type"] != "Offer" or data["url"] != row["url"]
            or data["priceCurrency"] != "AUD" or expiry < today):
        raise ValueError("Changed or expired single-item offer")
    amount, = re.findall(r'id="convert" amount= "([0-9.]+)"', page)
    value = data["price"]
    if (not all(re.fullmatch(r"[0-9]+(?:\.[0-9]{1,2})?", v) for v in (amount, value))
            or Decimal(value) <= 0 or Decimal(value) != Decimal(amount)):
        raise ValueError("Inconsistent AUD price")
    state = data["availability"].removeprefix("https://schema.org/") if isinstance(data["availability"], str) else None
    if state not in ("InStock", "OutOfStock") or (state == "InStock" and row["sold_out_badge"]):
        raise ValueError("Unknown or conflicting availability")
    return dict(price_aud=value, availability=state, price_valid_until=expiry.isoformat())


def detail(page, row, today):
    if "\ufffd" in page:
        raise ValueError("Incomplete page")
    # Keep the retailer's delimiter at the end of the specifications.
    page = re.sub(r"<!--(?! SHIPPING -->).*?-->", "", page, flags=re.S)
    link, = re.findall(r'<link rel="canonical" href="([^"]+)"', page)
    title, = re.findall(r'<h1\b[^>]*>(.*?)</h1>', page, re.S)
    # Cards can cut a long colour or size off mid-word at character 76.
    full = clean(title)
    if not same_page(row["url"], link) or not title_matches(row["title"], full):
        raise ValueError("Unexpected product or title")
    scripts = re.findall(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', page, re.S)
    product, = [v for v in map(json.loads, scripts) if isinstance(v, dict) and v.get("@type") in ("Product", "ProductGroup")]
    section, = re.findall(r'id="productSpecificsCollapse"(.*?)<!-- SHIPPING -->', page, re.S)
    items = re.findall(r"<p\b[^>]*>(.*?)</p>", section, re.S)
    if not items or len(items) != section.count("<p"):
        raise ValueError("Incomplete specifications")
    fields = []
    for item in items:
        key, sep, value = clean(item).partition(":")
        if not sep or not key.strip() or not value.strip():
            raise ValueError("Missing specification label or value")
        if key.strip() not in ("Barcode", "Loc"):
            fields.append(dict(label=key.strip(), value=value.strip()))
    sku, = [f["value"] for f in fields if f["label"] == "SKU"]
    if product["sku"] != sku or not any(f["label"] == "Brand" for f in fields):
        raise ValueError("Changed product identifiers")
    return dict(row, title=full, specifications=fields, offer=offer(page, product, row, today))


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("category", choices=PAGES)
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--item", help="exact product handle from this category page")
    parser.add_argument("--json", action="store_true")
    url = ROOT + "gear/camping/"

    def meta():
        return provenance(url, OWNER, licence="Copyright Wildfire Sports & Trek. No open licence identified.")

    try:
        args = parser.parse_args(argv)
        if not 1 <= args.page <= 20 or (args.item is not None and not re.fullmatch(HANDLE, args.item)):
            raise Invalid("Use page 1–20 and an exact listed handle")
        base = url + PAGES[args.category] + "/"
        url = base if args.page == 1 else base + f"?pgnum={args.page}"
        index, total, pages, skipped = listing(fetch(url), base, args.page)
        info = meta()
        summary = dict(total=total, page=args.page, pages=pages, page_size=len(index) + len(skipped),
                       paging_complete=pages == 1, partial=pages > 1 or bool(skipped),
                       skipped_count=len(skipped), skipped=skipped, note=NOTE)
        if not total:
            summary.update(paging_complete=True, note="No products listed. Availability unknown. " + NOTE)
            return result_envelope([], dict(info, returned=0, **summary))
        unidentified = any(key.startswith("card ") for key in skipped)
        missing = args.item is not None and args.item not in index
        if not index or (missing and (args.item in skipped or unidentified)):
            message = f"Item {args.item} unknown" if args.item else "No verifiable products"
            return error_envelope(6, f"{message}. Skipped ({len(skipped)}): {', '.join(skipped)}",
                                  dict(info, returned=0, **summary))
        rows = list(index.values())
        if args.item is not None:
            if args.item not in index:
                raise Invalid("Item absent from this page. Recheck the page number and handle.")
            row = index[args.item]
            url = row["url"]
            time.sleep(1)
            rows = [detail(fetch(url), row, datetime.now(ZoneInfo("Australia/Brisbane")).date())]
            info = dict(meta(), listing=info)
        info.update(returned=len(rows), **summary)
        return result_envelope(rows, info)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Brisbane time zone data required", meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta(),
                              retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError) as exc:
        return error_envelope(6, f"Could not verify camping catalogue: {exc}", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print("Page {page}/{pages}, {page_size} of {total} items, {returned} returned. {note}".format(**info))
        if info["skipped"]:
            print(f"Partial listing. Skipped ({info['skipped_count']}): {', '.join(info['skipped'])}")
        for row in data["results"]:
            print(row["title"], row["handle"], "SOLD OUT" if row["sold_out_badge"] else "", row["url"])
            if row["from_price_aud"]:
                print("From AUD", row["from_price_aud"], "(category listing)")
            if "specifications" in row:
                if row["offer"]:
                    print("AUD {price_aud} | {availability} | listed through {price_valid_until}".format(**row["offer"]))
                else:
                    print("Grouped variants. Individual price and stock unknown.")
                for field in row["specifications"]:
                    print(field["label"], field["value"], sep=" | ")
        if "listing" in info:
            print(info["listing"]["source_url"], "retrieved", info["listing"]["retrieved_at"])
        print(info["source_url"], "retrieved", info["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
