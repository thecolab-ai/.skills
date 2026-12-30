#!/usr/bin/env python3
"""Canonical Python CLI for nz-ecrotek."""
from __future__ import annotations

import argparse
from collections import Counter
import unicodedata
import html
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit
import re
import json
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

from provenance import error_envelope, provenance, result_envelope

SOURCE_URL = "https://www.ecrotek.co.nz/products/hiveware-frames"
PUBLISHER = "Ecrotek Limited"
LICENCE = "© Ecrotek, no open licence identified"


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


BASE = "https://www.ecrotek.co.nz"
SIZE = 12
MIN_CATEGORIES = 153
NOTE = ("One category page only. Prices are displayed dollars +GST (NZD assumed). "
        "Price date, pack basis beyond title, variant prices and stock unknown. "
        "Buttons are storefront labels, not availability guarantees.")


def check(test, reason):
    if not test:
        raise ValueError(reason)


def clean(text):
    return " ".join(html.unescape(text).split())


def categories(page):
    check(page.endswith("</html>") and "\ufffd" not in page, "incomplete catalogue")
    links = re.findall(r'<a [^>]*class="js-nav-link"[^>]*>.*?</a>', page)
    check(len(links) == page.count('class="js-nav-link"') >= MIN_CATEGORIES, "missing categories")
    entries, skipped = [], []
    for index, link in enumerate(links, 1):
        match = re.fullmatch(r'<a href="/products/([a-z0-9-]+)" class="js-nav-link" '
                             r'data-title="([^"]*)"[^>]*>([^<]+)</a>', link)
        if not match or not clean(match[3]) or clean(match[2]) != clean(match[3]):
            name = re.search(r'href="/products/([a-z0-9-]+)"', link)
            skipped.append(f"Category {index} ({name[1] if name else 'unlabelled'}) invalid link or label")
            continue
        entries.append((match[1], clean(match[3])))
    check(entries, "no verifiable category links")

    # The featured menu uses separate list items, with no js-nav-link or data-slug.
    featured = re.findall(r'<ul class="filter-category-list filter-category-list--featured">(.*?)</ul>', page)
    active = re.findall(r'js-nav-cat active" data-slug="([^"]+)"', page)
    if "filter-category-list--featured" in page:
        check(len(featured) == 1, "unverified featured menu")
        items = re.findall(r'<li class="filter-category (active)?"> (.*?) </li>', featured[0])
        check(0 < len(items) == featured[0].count("<li"), "unverified featured links")
        links.extend(link for _, link in items)
        for index, (selected, link) in enumerate(items, 1):
            match = re.fullmatch(r'<a href="/products/([a-z0-9-]+)"><i class="icon icon--[a-z-]+"></i> ?([^<]+)</a>', link)
            if not match or not clean(match[2]):
                check(not selected, "invalid active featured category")
                skipped.append(f"Featured category {index} invalid link or label")
                continue
            entries.append((match[1], clean(match[2])))
            if selected:
                active.append(match[1])

    # A damaged label still makes another link with the same slug ambiguous.
    counts = Counter(slug for link in links for slug in re.findall(r'href="/products/([a-z0-9-]+)"', link))
    labels = {}
    for slug, title in entries:
        if counts[slug] > 1:
            skipped.append(f"Duplicate category {slug} ({title})")
        else:
            labels[slug] = title
    check(labels, "no distinct categories")
    return labels, active, skipped


def paging(page, slug, number, count):
    nav = re.findall(r'<ul class="nav pagination js-pagination">(.*?)</ul>', page)
    if not nav:
        check(number == 1 and 'pagination' not in page
              and not re.search(r"""rel\s*=\s*['"]?next\b|[?&]pageNum=""", html.unescape(page), re.I),
              "missing pagination")
        return None, False
    check(len(nav) == 1, "multiple pagers")
    active = re.findall(r'<li class="item active"> <a data-page="(\d+)"', nav[0])
    check(active == [str(number)], "requested page was not returned")
    for direction, step in (("prev", -1), ("next", 1)):
        links = re.findall(rf'<li class="{direction} item (disabled)?"><a [^>]*href="([^"]+)" '
                           r'data-page="(\d+)"', nav[0])
        check(len(links) == 1, "missing page control")
        disabled, link, target = links[0]
        dest = number if disabled else number + step
        check(link == f"/products/{slug}?pageNum={dest}" and target == str(dest), "page link mismatch")
        if direction == "prev":
            check(bool(disabled) == (number == 1), "unexpected previous page")
        else:
            check(not disabled or number > 1, "unexpected final page")
            check(disabled or count == SIZE, "truncated product list")
            return None if disabled else dest, True


def product(card, page_number):
    (path, title), = re.findall(r'<a href="(/product/[a-zA-Z0-9-]+)" class="product-list-title-link">([^<]+)</a>', card)
    check(clean(title) and card.count(f'href="{path}"') == 2, "missing title or mismatched product link")
    amount, = re.findall(r'<h5 class="product-list-price">\$([0-9]{1,3}(?:,[0-9]{3})*\.[0-9]{2}) '
                         r'<small class="gst">\+GST</small></h5>', card)
    check(card.count('product-list-price') == 1 and float(amount.replace(",", "")) > 0,
          "unexpected price or GST")
    (action, sku, button), = re.findall(r'<a href="#" class="([^"]*product-list-button[^"]*)" '
                                       r'[^>]*data-mastersku="([^"]+)"[^>]*>([^<]+)</a>', card)
    check(clean(sku), "blank master SKU")
    notices = re.findall(r'<div class="out-of-stock">([^<]+)<br/>[0-9 ]*</div>', card)
    check(card.count("out-of-stock") == len(notices), "unreadable availability note")
    if button == "Add to cart":
        check(not notices and action in ("product-list-button button js-add-product",
                                         "product-list-button button js-add-variant"), "unexpected order label")
    else:
        check(button == "Make an enquiry" and action.endswith("js-enquiry-product")
              and len(notices) == 1 and clean(notices[0]), "missing enquiry label")
    return dict(title=clean(title), master_sku=clean(sku), price_dollars_ex_gst=amount.replace(",", ""),
                button_label=button, enquiry_note=clean(notices[0]) if notices else None,
                product_url=BASE + path, page=page_number)


def products(page, slug, number):
    skipped = []
    cards = []
    listings = re.findall(r'<ul class="product-list grid-row">(.*?)</ul>', page)
    empty = '<div class="js-product-list"> <div class="no-results">No results were found.</div> </div>'
    if empty in page:
        visible = clean(re.sub(r"<[^>]*>", " ", page))
        check(page.count("js-product-list") == page.count('class="no-results"') == 1
              and not re.search(r"""rel\s*=\s*['"]?next\b|[?&]pageNum=""", page, re.I)
              and not re.search(r"unable to load|unavailable|maintenance|server error|bad gateway|"
                                r"temporarily offline|service outage|something went wrong", visible, re.I),
              "unverified empty category")
        check(number == 1, "Missing requested category page")
        check(not listings and "product-list-item" not in page and "data-mastersku" not in page,
              "conflicting empty category and product listings")
        rows = []
    else:
        check(len(listings) == 1 and 'class="no-results"' not in page, "missing or conflicting product list")
        listing = listings[0]
        cards = re.findall(r'<li class="product-list-item grid-col s-6 m-4">(.*?)</li>', listing)
        check(0 < len(cards) == listing.count("<li") == page.count('product-list-item') <= SIZE,
              "empty or changed product list")
        rows = []
        for index, card in enumerate(cards, 1):
            try:
                rows.append(product(card, number))
            except ValueError:
                identifier = (re.search(r'data-mastersku="([^"]+)"', card)
                              or re.search(r'product-list-title-link">([^<]+)', card))
                name = clean(identifier[1]) if identifier else "unlabelled"
                skipped.append(f"Item {index} ({name}) unverified listing")
        # Count identifiers on damaged cards too, before trusting a surviving price.
        counts = Counter(clean(sku) for card in cards for sku in re.findall(r'data-mastersku="([^"]+)"', card))
        skipped.extend(f"Duplicate SKU {r['master_sku']} ({r['title']})" for r in rows
                       if counts[r["master_sku"]] > 1)
        rows = [r for r in rows if counts[r["master_sku"]] == 1]
        check(rows, "no verifiable products. " + ", ".join(skipped))
    next_page, paged = paging(page, slug, number, len(cards))
    return rows, dict(page=number, page_count=len(cards), next_page=next_page,
                      partial=paged or bool(skipped), paging_complete=not paged,
                      skipped=skipped, skipped_count=len(skipped), total=None if paged else len(cards))


def fetch_page(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"www.ecrotek.co.nz"}, timeout=18, max_bytes=800_000,
                                         expect_json=False)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.netloc != expected.netloc
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or sorted(parse_qsl(actual.query, keep_blank_values=True))
            != sorted(parse_qsl(expected.query, keep_blank_values=True))):
        raise ValueError("Unexpected category redirect")
    return body.decode("utf-8", "replace")


def read(argv):
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    parser = ArgumentParser(description="Ecrotek NZ beekeeping catalogue", allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    cats = commands.add_parser("categories", allow_abbrev=False)
    items = commands.add_parser("products", allow_abbrev=False)
    items.add_argument("slug", help="exact category slug from categories")
    items.add_argument("--page", type=int, default=1)
    for sub in (cats, items):
        sub.add_argument("--query", help="part of category name or slug, or product name or master SKU")
        sub.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = plain(args.query or "")
        if args.query is not None and not term:
            raise InputError("Supply a nonblank query")
        url = SOURCE_URL
        if args.command == "products":
            if not re.fullmatch(r"[a-z0-9-]{1,100}", args.slug):
                args.slug = plain(args.slug).replace(" ", "-")
            if not re.fullmatch(r"[a-z0-9-]{1,100}", args.slug) or not 1 <= args.page <= 100:
                raise InputError("Use a category slug and page 1 to 100")
            url = BASE + "/products/" + args.slug
            if args.page > 1:
                url += f"?pageNum={args.page}"
        meta = provenance(url, PUBLISHER, licence=LICENCE)
        page = fetch_page(url)
        meta = provenance(url, PUBLISHER, licence=LICENCE)
        meta.update(updated_at=None)
        page = re.sub(r"<!--.*?-->|<(script|style|template|noscript)\b.*?</\1>", "", page, flags=re.I | re.S)
        page = " ".join(page.split())
        labels, active, skipped = categories(page)
        if args.command == "categories":
            rows = [dict(title=name, slug=slug, url=BASE + "/products/" + slug)
                    for slug, name in labels.items()]
            field = "slug"
            meta.update(total=len(rows) + len(skipped), partial=bool(skipped), paging_complete=True,
                        skipped=skipped, skipped_count=len(skipped),
                        scope="Category filter links only. Directory date and freshness unknown.")
        else:
            if args.slug not in labels:
                check(not skipped, "cannot verify category in incomplete menu")
                raise InputError("Unknown category, see categories")
            check(active == [args.slug], "category mismatch")
            rows, info = products(page, args.slug, args.page)
            field = "master_sku"
            meta.update(category=labels[args.slug], slug=args.slug, scope=NOTE, **info)
        result = [r for r in rows if term in plain(r["title"]) or term in plain(r[field])]
        if not rows:
            meta["scope"] += " No products listed. Availability unknown."
        elif not result:
            check(not meta["skipped"], "cannot verify filter against skipped records. " + ", ".join(meta["skipped"]))
            raise InputError("No matching listing on this page")
        meta["returned"] = len(result)
        return result_envelope(result, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"Check category, page and network: {exc}", meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Invalid Ecrotek page: {exc}", meta)


def main(argv):
    data = read(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        print(f"Ecrotek | {m['source_url']} | retrieved {m['retrieved_at']}")
        print(m["scope"])
        if m["skipped"]:
            print(f"Skipped {m['skipped_count']}", ", ".join(m["skipped"]))
        if "page" in m:
            print(f"{m['returned']} of {m['page_count']} on page {m['page']} | "
                  f"total {m['total'] if m['total'] is not None else 'unknown'} | next page {m['next_page'] or 'none'}")
            for r in data["results"]:
                print(f"{r['title']} | {r['master_sku']} | ${r['price_dollars_ex_gst']} +GST | "
                      f"{r['enquiry_note'] or r['button_label']} | {r['product_url']}")
        else:
            print(f"{m['returned']} of {m['total']} category links")
            for r in data["results"]:
                print(f"{r['slug']} | {r['title']} | {r['url']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
