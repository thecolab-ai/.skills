#!/usr/bin/env python3
"""Read one search page of Guitar Factory Parramatta's Australian catalogue."""
import argparse
import html
import json
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

ROOT = "https://guitarfactory.com.au"
SOURCE = ROOT + "/search"
OWNER = "Guitar Factory Parramatta"
NOTE = ("Shop search can include loosely related products. Check the full title. "
        "Displayed AUD prices include GST, normally excluding delivery and transit insurance. "
        "Stock and prices are not guaranteed. Listing update dates unknown.")
CREDIT = "© Guitar Factory Parramatta. No open licence identified."
SIZE = 40
CARD = '<div class="card product-card has-bg-white">'
MONEY = r"\$(?:0|[1-9]\d{0,2}(?:,\d{3})*|[1-9]\d{3,})(?:\.\d{2})?"


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def text(raw):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", raw)).split())


def search_term(value):
    # Keep hyphenated models and internal apostrophes intact for Shopify.
    value = unicodedata.normalize("NFKD", value)
    value = "".join(c for c in value if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    value = re.sub("[‐‑‒–—―−]", "-", value)
    value = re.sub("[‘’ʼ]", "'", value)
    value = re.sub(r"""(?<!\w)(['"])(.+?)\1(?!\w)""", r"\2", value.replace("“", '"').replace("”", '"'))
    return " ".join(value.split())


def product_links(card):
    return re.findall(r'<a href="(/products/[^"?]+)\?_pos=(\d+)[^"]*"', card)


def product(card, position, links=None):
    if links is None:
        links = product_links(card)
    if len(links) != 2 or links[0] != links[1]:
        raise ValueError("Missing or inconsistent product links")
    path, pos = links[0]
    if int(pos) != position or not re.fullmatch(r"/products/(?:[a-zA-Z0-9_-]|%[0-9A-Fa-f]{2})+", path):
        raise ValueError("Unexpected product path or search position")
    title, = re.findall(r'<p class="has-no-margin">(.*?)</p>', card, re.S)
    title = text(title)
    if not title or "\ufffd" in title:
        raise ValueError("Missing or unreadable title")
    price_area, = re.findall(r'<div class="card__price">(.*?)</small>', card, re.S)
    main, = re.findall(r'<h5 class="subtitle [^"]+">(.*?)</h5>', price_area, re.S)
    if "<" in main or re.search(r"line-through|<(?:del|strike)\b", price_area, re.I):
        raise ValueError("Decorated or struck current price")
    current = text(main)
    struck = [text(s) for s in re.findall(r"<s>(.*?)</s>", price_area, re.S)]
    stock, = re.findall(r'<small class="[^"]+">(.*)$', price_area, re.S)
    stock = text(stock)
    if stock not in ("IN STOCK", "OUT OF STOCK"):
        raise ValueError("Unrecognised stock label")
    if (len(struck) > 1 or not all(re.fullmatch(MONEY, p) for p in [current, *struck])
            or text(price_area) != " ".join([current, *struck, stock])):
        raise ValueError("Unrecognised or qualified price")
    badge = re.search(r'<div class="product-card__discount">\s*<div class="has-font-semibold">'
                      r'\s*(\d{1,3}% OFF)\s*</div>', card)
    return dict(position=position, title=title, url=ROOT + path, price_aud=current,
                crossed_out_aud=struck[0] if struck else None, stock_label=stock,
                discount_label=badge[1] if badge else None)


def parse(page, url, term, number):
    page = visible_html(page, keep_scripts=True, prices=True)
    if "</html>" not in page or 'Shopify.currency = {"active":"AUD"' not in page:
        raise ValueError("Incomplete page or unexpected currency")
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b[^>]*>.*?</\1>", "", page, flags=re.I | re.S)
    main, = re.findall(r'<main id="MainContent"[^>]*>(.*?)</main>', page, re.S)
    (count, echoed), = re.findall(r'<h1>(\d+) results for "(.*?)"</h1>', main, re.S)
    total = int(count)
    if html.unescape(echoed) != term or 'name="type" value="product"' not in main:
        raise ValueError("Search or product filter changed")
    start = (number - 1) * SIZE
    inputs = re.findall(r'<input [^>]*name="q"[^>]*>', main)
    if inputs:
        query_input, = inputs
        value, = re.findall(r'\svalue="([^"]*)"', query_input)
        if html.unescape(value) != term:
            raise ValueError("Search box disagrees with result heading")
    if "<p>No products found.</p>" in main:
        # The query itself can contain words such as "next" or "unavailable".
        grid = main.replace(f'<h1>{count} results for "{echoed}"</h1>', "", 1)
        if inputs:
            grid = grid.replace(query_input, "", 1)
        if (re.search(r"""<(?:link|a)\b[^>]*\brel\s*=\s*['"]?next\b""", page, re.I)
                or start < total or grid.count('id="product_grid"') != 1
                or text(grid) not in ("Search No products found.", "No products found.")
                or grid.count("<p>No products found.</p>") != 1
                or not re.search(r'<div [^>]*id="product_grid">\s*<div class="column is-full">\s*'
                                 r'<p>No products found\.</p>\s*</div>\s*</div>', grid)
                or re.search(r"unavailable|unable to load|maintenance|try again later|something went wrong|"
                             r"\berror\b|\bnext\b|[?&;](?:page|pgnum)=\d|"
                             r"product-card|/products/|collection_pagination", grid, re.I)):
            raise ValueError("Inconsistent empty product grid")
        if number > 1:
            raise InputError("Page outside search results")
    cards = re.split(r'<div class="card product-card [^"]*">', main)[1:]
    if ((not cards and (total or "<p>No products found.</p>" not in main))
            or len(cards) != min(SIZE, total - start) or len(cards) != main.count('class="card product-card ')):
        raise ValueError("Unexpected page size")
    more = start + len(cards) < total
    if total > SIZE:
        nav, = re.findall(r'<nav [^>]*id="collection_pagination">(.*?)</nav>', main, re.S)
        active, = re.findall(r'<li class="is-active">\s*<a>(\d+)</a>', nav)
        link, = re.findall(r'<a href="([^"]*)">></a>', nav)
        target = urlsplit(html.unescape(link))
        if (int(active) != number or bool(link) != more or
                (more and (target.path != "/search" or parse_qs(target.query) !=
                           dict(q=[term], type=["product"], page=[str(number + 1)])))):
            raise ValueError("Inconsistent pagination")
    elif 'id="collection_pagination"' in main:
        raise ValueError("Unexpected pagination")
    rows, skipped = [], []
    links = [product_links(card) for card in cards]
    # Count once per card, even when its stock or price is unreadable.
    counts = Counter()
    for group in links:
        counts.update({ROOT + path for path, _ in group})
    for pos, (card, group) in enumerate(zip(cards, links), start + 1):
        try:
            row = product(card, pos, group)
            if counts[row["url"]] > 1:
                raise ValueError("Repeated product link")
            rows.append(row)
        except ValueError as exc:
            titles = re.findall(r'<p class="has-no-margin">(.*?)</p>', card, re.S)
            skipped.append(dict(position=pos, title=text(titles[0]) if len(titles) == 1 else None,
                                reason=str(exc)))
    capped = total >= 1000
    warning = NOTE + (" Search may be capped at 1,000. Narrow the query." if capped else "")
    meta = provenance(url, OWNER, licence=CREDIT)
    meta.update(total=total, page=number, returned=len(rows), next_page=number + 1 if more else None,
                paging_complete=not more, possibly_capped=capped, skipped=skipped, skipped_count=len(skipped),
                partial=bool(skipped or capped), warning=warning)
    if not total:
        meta["warning"] += " No products listed. Stock unknown."
    elif not rows:
        return error_envelope(6, "No verified product cards", meta)
    return result_envelope(rows, meta)


def fetch_page(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={"guitarfactory.com.au"}, timeout=16, max_bytes=1500000, expect_json=False)
    requested, landed = urlsplit(url), urlsplit(final)
    expected = parse_qs(requested.query, keep_blank_values=True, strict_parsing=True)
    actual = parse_qs(landed.query, keep_blank_values=True, strict_parsing=True)
    # Shopify's canonical first page omits page=1.
    actual.setdefault("page", ["1"])
    if (landed.scheme != "https" or landed.netloc.lower() != requested.netloc.lower()
            or landed.path.rstrip("/") != requested.path.rstrip("/") or expected != actual):
        raise ValueError("Redirect changed the requested page or filters")
    return body.decode("utf-8", "replace")


def query(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("term", help="shop search term or model")
    parser.add_argument("--literal", action="store_true", help="keep the original accents, punctuation and spacing")
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    url = SOURCE
    try:
        args = parser.parse_args(argv)
        term = args.term.strip() if args.literal else search_term(args.term)
        if not 1 <= len(term) <= 100 or not term.isprintable() or not any(c.isalnum() for c in term):
            raise InputError("Supply 1–100 printable search characters including letters or digits")
        if not 1 <= args.page <= 25:
            raise InputError("Choose a page from 1 to 25")
        url += "?" + urlencode(dict(q=term, type="product", page=args.page))
        page = fetch_page(url)
        return parse(page, url, term, args.page)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER),
                              retry_after=getattr(exc, "retry_after", None))
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify shop listings: {exc}", provenance(url, OWNER))


def main(argv):
    data = query(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], meta.get("skipped", ""), file=sys.stderr)
    else:
        print(OWNER, "| {returned} of {total} | page {page} | next {next_page}".format(**meta))
        print(meta["warning"])
        if meta["partial"]:
            print("Partial results | skipped", meta["skipped_count"], meta["skipped"])
        for r in data["results"]:
            print(r["position"], r["title"], r["price_aud"], "crossed out " + (r["crossed_out_aud"] or "none"),
                  r["stock_label"], r["discount_label"] or "", r["url"], sep=" | ")
        print(meta["source_url"], "retrieved", meta["retrieved_at"], CREDIT)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
