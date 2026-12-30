#!/usr/bin/env python3
"""Read one NZ BrewShop category page with listing prices and order labels."""
import argparse
from collections import Counter
from decimal import Decimal
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qsl, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import provenance, result_envelope, error_envelope

HOST = "www.brewshop.co.nz"
BASE = "https://" + HOST
PAGES = {"specials": "/brewshop-specials", "equipment": "/brewing-equipment/", "kegging": "/kegging"}
NOTE = ("NZD displayed to this connection. Prices vary by location. Run from New Zealand for NZ pricing. "
        "GST treatment unverified. Delivery excluded. Option prices, stock quantities and update time unknown.")
AMOUNT = r"\$(?:[1-9]\d{0,2}(?:,\d{3})+|[1-9]\d*|0)\.\d{2}"
TITLE = r'<p class="card-title heading--4">(.*?)</p>'


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def one(pattern, text):
    hit, = re.findall(pattern, text, re.S)
    return hit.strip()


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def card(block):
    # The template includes empty, hidden MSRP and previous-price fields.
    block = re.sub(r'<div class="price-section [^"]*" style="display: none;">[^<]*<span [^>]+>\s*</span>\s*</div>',
                   "", block)
    block = re.sub(r'<span class="price-label" style="display: none;">\s*</span>', "", block)
    block = block.replace('<span class="price-now-label" style="display: none;">Now:</span>', "")
    if ("\ufffd" in block or re.search(r'<(?:s|strike|del|template|script)\b|<[^>]*(?:\bhidden\b|display\s*:\s*none|line-through)',
                                        block, re.I)):
        raise ValueError
    title = one(TITLE, block)
    url = one(r'<a href="([^"]+)"', title)
    name = clean(title)
    figure = one(r'<figure class="card-figure">(.*?)</figure>', block)
    if (not name or not re.fullmatch(re.escape(BASE) + r"/[a-zA-Z0-9_./%-]+", url)
            or ".." in url or '<a href="' + url + '"' not in figure):
        raise ValueError
    caption = clean(one(r'<figcaption class="card-figcaption">(.*?)</figcaption>', figure))
    match = re.fullmatch(r"Quick view (Add to Cart|Choose Options|Out of stock|Pre-Order Now)", caption)
    section = one(r'<div class="price-section price-section--withTax\s*"\s*>(.*?)</div>', block)
    price = one(r'<span data-product-price-with-tax class="price price--withTax(?: price-now-section)?">([^<]+)</span>', section)
    amounts = price.split(" - ")
    if (not match or clean(section) != price or block.count("data-product-price-with-tax") != 1
            or len(amounts) > 2 or any(not re.fullmatch(AMOUNT, v) or v == "$0.00" for v in amounts)):
        raise ValueError
    amounts = [v[1:].replace(",", "") for v in amounts]
    if len(amounts) == 2 and Decimal(amounts[0]) >= Decimal(amounts[1]):
        raise ValueError
    brands = re.findall(r'<p(?=\s)[^>]*\sdata-test-info-type="brandName"[^>]*>([^<]+)</p>', block)
    previous = re.findall(r'<span data-product-non-sale-price-with-tax(?=[\s=>])[^>]*>([^<]*)</span>', block)
    old = previous[0].strip() if len(previous) == 1 else ""
    return dict(name=name, order_label=match[1], displayed_nzd=" - ".join(amounts), url=url,
                brand=(clean(brands[0]) or None) if len(brands) == 1 else None,
                non_sale_nzd=old[1:].replace(",", "") if re.fullmatch(AMOUNT, old) and old != "$0.00" else None)


def page_url(category, page):
    return BASE + PAGES[category] + (f"?page={page}" if page > 1 else "")


def parse(page, category, number):
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b[^>]*>.*?</\1>", " ", page, flags=re.S | re.I)
    base = BASE + PAGES[category]
    if ("</html>" not in page or one(r'data-currency-code="([^"]+)"', page) != "NZD"
            or one(r"<link rel='canonical' href='([^']+)'", page) != page_url(category, number)
            or one(r"<h1\b[^>]*>(.*?)</h1>", page) != category.title()):
        raise ValueError("Unexpected category, page or currency")
    main = one(r'<main [^>]*id="product-listing-container"[^>]*>(.*?)</main>', page)
    empty = "There are no products listed under this category."
    if re.fullmatch(r"<p>" + re.escape(empty) + r'</p>\s*<div data-content-region="category_below_content"></div>', main):
        if (re.search(r"""rel\s*=\s*['"]next|pagination-item--next|load more|class="productGrid"|class="card-title\b""",
                      page, re.I) or re.search(r"maintenance|unavailable|unable to load", clean(page), re.I)):
            raise ValueError("Conflicting empty category information")
        if number > 1:
            raise Invalid("Page beyond results")
        if re.search(r"""rel\s*=\s*['"]prev""", page, re.I):
            raise ValueError("Unexpected previous page")
        return [], dict(category=category, page=number, page_count=0, total=0, returned=0,
                        next_page=None, paging_complete=True, partial=False, skipped=[], skipped_count=0, skipped_names={},
                        updated_at=None, note=NOTE + " No products listed in this category. Stock unknown.")
    if empty in main:
        raise ValueError("Conflicting category information")
    grid = one(r'<ul class="productGrid">(.*?)</ul>', main)
    current = re.findall(r'pagination-item--current">\s*<a[^>]*>(\d+)</a>', main)
    next_links = re.findall(r'<link rel="next" href="([^"]+)"', page)
    prev_links = re.findall(r'<link rel="prev" href="([^"]+)"', page)
    buttons = re.findall(r'pagination-item--next">\s*<a[^>]*href="([^"]+)"', main)
    more = bool(next_links)
    if (current != ([str(number)] if more or number > 1 else [])
            or prev_links != ([base + f"?page={number-1}"] if number > 1 else [])
            or next_links != ([page_url(category, number+1)] if more else []) or buttons != next_links
            or (not more and any(int(n) > number for n in re.findall(r'class="pagination-link"[^>]*>(\d+)</a>', main)))):
        raise ValueError("Inconsistent page navigation")
    parts = re.split(r"(?=<li\b)", grid)[1:]
    total = max(len(parts), grid.count("<article"), grid.count('data-test-info-type="price"'), 12 if more else 0)
    candidates, skipped, skipped_names = [], [], {}
    for pos, part in enumerate(parts, 1):
        label = f"page {number} card {pos}"
        try:
            if (not part.startswith('<li class="product">') or part.count("<article") != 1
                    or part.count("</article>") != 1 or part.count("</li>") != 1):
                raise ValueError
            candidates.append((label, card(part)))
        except ValueError:
            skipped.append(label)
            titles = re.findall(TITLE, part, re.S)
            if len(titles) == 1 and clean(titles[0]):
                skipped_names[label] = clean(titles[0])
    skipped.extend(f"page {number} missing card {i+1}" for i in range(total - len(parts)))
    counts = Counter(item["url"] for _, item in candidates)
    rows = []
    for label, item in candidates:
        if counts[item["url"]] > 1:
            skipped.append(label + " duplicate " + item["url"])
            skipped_names[skipped[-1]] = item["name"]
        else:
            rows.append(item)
    if not rows:
        raise ValueError("No verifiable listings")
    return rows, dict(category=category, page=number, page_count=total, total=None, returned=len(rows),
                      next_page=number + 1 if more else None, paging_complete=not more, partial=bool(skipped),
                      skipped=skipped, skipped_count=len(skipped), skipped_names=skipped_names, updated_at=None, note=NOTE)


def fetch_reply(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], timeout=20, max_bytes=2000000)
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != HOST or actual.port not in (None, 443)
            or actual.path.removesuffix("/") != requested.path.removesuffix("/")
            or sorted(parse_qsl(actual.query, keep_blank_values=True, errors="strict"))
            != sorted(parse_qsl(requested.query, keep_blank_values=True, errors="strict"))):
        raise ValueError("Redirect changed the requested page or search parameters")
    return body.decode("utf-8", "replace")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("category", type=plain, choices=PAGES)
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    url = BASE + "/"

    def meta():
        return provenance(url, "BrewShop", licence="© Brewshop.co.nz. No open licence identified.")

    try:
        args = parser.parse_args(argv)
        if not 1 <= args.page <= 999:
            raise Invalid("Use page 1 to 999")
        url = page_url(args.category, args.page)
        page = fetch_reply(url)
        rows, detail = parse(page, args.category, args.page)
        return result_envelope(rows, dict(meta(), **detail))
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), meta(), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Could not verify BrewShop listings ({exc})", meta())


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(m["category"], "page", m["page"], m["returned"], "of", m["page_count"],
              "cards. Next page", m["next_page"] or "none")
        print(m["note"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"],
                  *(f"{label} ({m['skipped_names'][label]})" if label in m["skipped_names"] else label
                    for label in m["skipped"]))
        for row in data["results"]:
            label = row["name"] + (f" ({row['brand']})" if row["brand"] else "")
            price = "NZD " + row["displayed_nzd"]
            if row["non_sale_nzd"]:
                price += " (non-sale NZD " + row["non_sale_nzd"] + ")"
            print(label, price, row["order_label"], row["url"], sep=" • ")
        print(m["source_url"], "retrieved", m["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
