#!/usr/bin/env python3
"""Find RSEA Safety Australia links and read a product price."""
import unicodedata
import argparse
import html
import json
import re
import sys
from xml.etree import ElementTree as ET
from decimal import Decimal
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

ROOT = "https://www.rsea.com.au/"
INDEX = ROOT + "documents/sitemap.xml"
DEPARTMENTS = {"hardware", "workplace-safety", "ppe"}
INDEX_NOTE = ("Undated sitemap URL matches only, including possible categories and stale links. "
              "Use product to check a page. Other sections and unclassified links excluded.")
PRODUCT_NOTE = ("Undated listed AUD price including GST. No confirmation of offer period, "
                "variants, bulk rates, stock, delivery charges or suitability.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def require(value, message):
    if not value:
        raise ValueError(message)


def clean_markup(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def amount(value):
    require(re.fullmatch(r"(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)\.[0-9]{2}", value),
            "Invalid displayed amount")
    return value.replace(",", "")


def one(pattern, text):
    matches = re.findall(pattern, text, re.S)
    require(len(matches) == 1, "Missing or ambiguous product field")
    return matches[0]


def valid(path):
    return path.split("/")[0] in DEPARTMENTS and re.fullmatch(r"[a-z-]+(?:/[a-zA-Z0-9-]+)+", path)


def find(xml, query):
    root = ET.fromstring(xml)
    ns, _, tag = root.tag.partition("}")
    require(ns.removeprefix("{http://") == "www.sitemaps.org/schemas/sitemap/0.9" and tag == "urlset",
            "Invalid sitemap")
    ns += "}"
    require(not any("next" in node.get("rel", "").lower().split() for node in root.iter()),
            "Paged sitemap")
    seen = set()
    rows = []
    skipped = []
    sections = set()
    for number, entry in enumerate(root, 1):
        require(entry.tag == ns + "url", "Unexpected sitemap layout")
        locs = entry.findall(ns + "loc")
        url = entry.findtext(ns + "loc") or ""
        if url == ROOT.rstrip("/") and len(locs) == 1:
            continue
        if len(locs) != 1 or not url.startswith(ROOT) or len(locs[0]):
            skipped.append(f"entry {number} (invalid location)")
            continue
        path = url[len(ROOT):]
        department = path.split("/")[0]
        if department not in DEPARTMENTS or "/" not in path:
            continue
        if not valid(path) or len(path) > 400 or path in seen:
            label = path if path in seen else department + " invalid path"
            skipped.append(f"entry {number} ({label})")
            continue
        seen.add(path)
        sections.add(department)
        words = plain(path)
        if all(word in words for word in query):
            rows.append(dict(path=path, url=url))
    require(sections == DEPARTMENTS, "Missing sitemap sections")
    note = INDEX_NOTE
    if skipped:
        warning = f"Skipped {len(skipped)} sitemap records: " + ", ".join(skipped)
        require(rows, "No verified match. " + warning)
        note += " " + warning
    if not rows:
        raise InputError("No matching URL in the three sitemap sections")
    return rows, dict(total_links=len(seen), note=note, skipped_count=len(skipped), skipped_rows=skipped)


def product(text, url, final_url):
    text = visible_html(text, keep_scripts=True)
    text = re.sub(r"<!--.*?-->|<template\b[^>]*>.*?</template>", "", text, flags=re.I | re.S)
    require("</html>" in text and "\ufffd" not in text, "Incomplete RSEA page")
    page = re.sub(r"<(script|style|svg)\b[^>]*>.*?</\1>", "", text, flags=re.S | re.I)
    require(not re.search(r"service unavailable|site (?:is )?under maintenance|unable to load product", page, re.I),
            "Product page unavailable")
    canonical = one(r'rel="canonical" href="([^"]+)"', page)
    require(canonical.startswith(ROOT) and valid(canonical[len(ROOT):])
            and canonical.lower() == final_url.lower(), "Different canonical URL")
    note = PRODUCT_NOTE
    if canonical != url:
        note += " Redirect or alias. SKU and price refer to the canonical product only."
    title = clean_markup(one(r'<h1 class="widget-product-title page-title\s*">([^<]+)</h1>', page))
    sku = clean_markup(one(r'<h4 class="subtitle product-subtitle\s*">Sku: ([^<]+)</h4>', page))
    require(sku and sku == one(r'\bproductCode: "([^"]+)"', text), "SKU mismatch")
    item = json.loads(one(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', text))
    offer = item["offers"]
    parent = 'data-bind="text: attributedProductsPriceRange"' in page
    if parent:
        products = json.loads(one(r'window\.products = (\[.*?\]);', text))
        require(isinstance(products, list) and len(products) == 1 and products[0]["ProductCode"] == sku,
                "Ambiguous parent product")
        price = one(r'^\$([0-9,.]+)$', products[0]["PriceForOneInc"])
        note += " Parent SKU offer only. Individual variant prices and range unknown."
    else:
        price = one(r'<span class="item-price"\s+data-bind="invisible: showAltPrice">\$([0-9,.]+)</span>', page)
    price = amount(price)
    require(title and item["@type"] == "Product" and title == clean_markup(item["name"])
            and offer["@type"] == "Offer" and offer["priceCurrency"] == "AUD"
            and Decimal(price) > 0
            and re.fullmatch(r"[0-9]+(?:\.[0-9]{1,2})?", offer["price"])
            and Decimal(price) == Decimal(offer["price"]), "Inconsistent title or AUD price")
    detail = page.split('<h1 class="widget-product-title')[1].split('<span class="item-price"')[0]
    logos = re.findall(r'class="brandlogo\s*">\s*<div[^>]*>\s*<img alt="([^"]+)" src="/images/BrandLogos/', detail)
    brand = clean_markup(logos[0]) if len(logos) == 1 else None
    was = None
    if "widget-productlist-original-price" in detail or "widget-productlist-sale-price" in detail:
        was = amount(one(r'class="widget-productlist-original-price">Was: \$([0-9,.]+)\s*</span>', detail))
        now = amount(one(r'class="widget-productlist-sale-price">Now: \$([0-9,.]+)<span', detail))
        require(Decimal(was) > Decimal(price) and now == price, "Inconsistent sale labels")
    info = dict(note=note, canonical_url=canonical, price_scope="parent" if parent else "product")
    return [dict(title=title, sku=sku, brand=brand or None, price_aud=price, was_aud=was)], info


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True)
    search = sub.add_parser("search", allow_abbrev=False)
    search.add_argument("words")
    detail = sub.add_parser("product", allow_abbrev=False)
    detail.add_argument("path", help="Path or URL from search")
    for cmd in (search, detail):
        cmd.add_argument("--json", action="store_true")
    url = ROOT
    retry = None

    def metadata():
        return provenance(url, "RSEA Safety", licence="© RSEA and licensors. No open licence identified.")

    try:
        args = parser.parse_args(argv)
        if args.command == "search":
            # NFKD would expand the trade mark in 3M™ into a spurious "tm".
            terms = plain(re.sub("[™®]", "", args.words).replace("×", "x"))
            query = re.findall("[a-z0-9]+", terms)
            if not query or re.search(r"[^a-z0-9 ./]", terms) or len(args.words) > 160:
                raise InputError("Use simple URL words separated by spaces or hyphens")
            url = INDEX
        else:
            path = args.path.removeprefix(ROOT)
            if not valid(path) or len(path) > 400:
                raise InputError("Supply the hardware, ppe or workplace-safety product path from search")
            url += path
        raw, _, final_url = nzfetch.fetch_bytes(url, allowed_hosts={"www.rsea.com.au"}, timeout=24,
                                               max_bytes=4_000_000, expect_json=False)
        page = raw.decode("utf-8", "replace")
        if url == INDEX:
            require(final_url in (INDEX, INDEX + "/"), "Unexpected sitemap redirect")
            rows, info = find(page, query)
        elif final_url.partition("?")[0] == ROOT + "page-not-found":
            raise InputError("Product redirected to RSEA's page-not-found")
        else:
            rows, info = product(page, url, final_url)
        info.update(latest_data=None, paging_complete=True, total=len(rows))
        doc = result_envelope(rows, dict(metadata(), **info))
        code = 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        retry = exc.retry_after
        if isinstance(exc, nzfetch.Blocked):
            code, message = 4, f"network error: blocked: {exc}"
        elif url != INDEX and exc.status == 404 and not exc.limited:
            code, message = 2, "Product not found (HTTP 404)"
        elif (url != INDEX and exc.status == 301 and not exc.limited
              and getattr(exc.__cause__, "url", "").partition("?")[0] == ROOT + "page-not-found"):
            code, message = 2, "Product redirected to RSEA's page-not-found"
        elif isinstance(exc, (nzfetch.UnexpectedReply, nzfetch.ResponseTooLarge)):
            code, message = 6, f"Unexpected response: {exc}"
        else:
            code, message = 5, f"network error: {exc}"
    except (ET.ParseError, ValueError, KeyError, TypeError, RecursionError) as exc:
        code, message = 6, f"Cannot verify RSEA listing: {exc}"
    if code:
        doc = error_envelope(code, message, metadata(), retry_after=retry)
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif code:
        print(f"Error: {message} ({url})", file=sys.stderr)
    else:
        meta = doc["meta"]
        print(f"{url} • {meta['retrieved_at']} • {meta['note']}")
        if url == INDEX:
            print(f"{len(rows)} matches from {meta['total_links']} links")
            for row in rows:
                print(row["url"])
        else:
            if meta["canonical_url"] != url:
                print("Canonical product:", meta["canonical_url"])
            row = rows[0]
            print(f"{row['title']} • SKU {row['sku']} • AUD {row['price_aud']}")
            if row["brand"]:
                print("Brand:", row["brand"])
            if row["was_aud"]:
                print("Was AUD", row["was_aud"])
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
