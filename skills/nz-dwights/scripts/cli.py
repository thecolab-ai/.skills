#!/usr/bin/env python3
"""Read a New Zealand Dwights Outdoors collection page."""
import argparse
from decimal import Decimal
from html import unescape
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qs, quote, unquote, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import provenance, result_envelope, error_envelope

HOST = "dwights.co.nz"
BASE = "https://" + HOST
HANDLE = r"[a-z0-9][a-z0-9_-]{0,200}"
PAGE_SIZE = 28
NOTE = ("One NZ storefront page. From prices and availability can cover different options. "
        "Stock by size or store and listing update dates unknown.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def read_source(url):
    data, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], max_bytes=4_000_000, timeout=20)
    requested, received = urlsplit(url), urlsplit(final)
    if (received.scheme != "https" or received.netloc != HOST
            or received.path.removesuffix("/") != requested.path.removesuffix("/")
            or parse_qs(received.query, keep_blank_values=True, errors="strict")
            != parse_qs(requested.query, keep_blank_values=True, errors="strict")):
        raise ValueError("Redirect changed the requested page or search")
    return data.decode("utf-8-sig")


def one(pattern, text):
    hits = re.findall(pattern, text, re.S)
    if len(hits) != 1:
        raise ValueError(f"Expected one match for {pattern}")
    return hits[0]


def collection_handle(value):
    if re.fullmatch(HANDLE, value):
        return value
    value = unicodedata.normalize("NFD", value.casefold())
    value = "".join(c for c in value if not unicodedata.combining(c) and c not in "\"'‘’“”ʼ")
    return re.sub(r"[-\s‐‑‒–—―−]+", "-", value.strip())


def amount(label):
    if not re.fullmatch(r"\$(?:\d{1,3}(?:,\d{3})*|\d+)\.\d{2}", label):
        raise ValueError("Invalid price")
    return label[1:].replace(",", "")


def product_handle(value):
    segment = unquote(value, errors="strict")
    if not re.fullmatch(r"[\w™®-]{1,250}", segment):
        raise ValueError("Invalid product path segment")
    return segment


def parse_card(card, handle):
    link = one(r'<a href="/products/([^"]+)" class="grid-product__link"', card)
    if product_handle(link) != handle:
        raise ValueError("Mismatched product link")
    title = unescape(one(r'class="grid-product__title [^"]*">([^<]+)</div>', card)).strip()
    if not title or "\ufffd" in title:
        raise ValueError("Missing or unreadable title")
    flag, price = one(r'data-dw-product-available="(true|false)"[^>]*>(.*?)</div>', card)
    price = re.sub(r"<(s|del|strike)\b[^>]*>.*?</\1>", "", price, flags=re.I | re.S)
    current = one(r'class="grid-product__member-current">([^<]+)</span>', price).strip()
    labels = re.findall(r'class="grid-product__member-label(?: [^"]*)?">([^<]+)</span>', price)
    original = re.findall(r'class="grid-product__price--original">([^<]+)</span>', price)
    if (len(original) > len(labels) or len(labels) > 1
            or (not labels and ("Regular price" in price or "SALE" in price))):
        raise ValueError("Changed offer labels")
    if (original and "SALE" in labels
            and Decimal(amount(current.removeprefix("from "))) >= Decimal(amount(original[0].strip()))):
        raise ValueError("Sale price contradicts original")
    # Quote only the saving printed on this card, including for "from" prices.
    savings = re.findall(r'<span class="grid-product__price--savings">\s*Save (\$[\d,.]+)\s*</span>', price)
    saving = None
    if (len(savings) == price.count("grid-product__price--savings") == 1
            and not re.search(r"<(?:del|s|strike)\b|\shidden\b|display\s*:\s*none|line-through", price, re.I)):
        try:
            saving = amount(savings[0])
        except ValueError:
            pass  # An unreadable optional badge does not change the price.
    return dict(title=title, saving_nzd=saving, url=BASE + "/products/" + quote(handle, safe="") + "?country=NZ",
                available=flag == "true", price_nzd=amount(current.removeprefix("from ")),
                from_price=current.startswith("from "), offer_label=labels[0].strip() if labels else None,
                original_nzd=amount(original[0].strip()) if original else None)


def parse_page(html, collection, page):
    if '</html>' not in html or one(r'Shopify.currency\s*=\s*\{"active":"([^"]+)"', html) != "NZD":
        raise ValueError("Incomplete page or currency other than NZD")
    # The currency declaration above is in a script, the grid and count are not.
    html = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", html, flags=re.S | re.I)
    if re.search(r"<h[12]\b[^>]*>\s*[^<>]*(?:scheduled maintenance|service unavailable)", html, re.I):
        raise ValueError("Collection unavailable")
    canonical = BASE + "/collections/" + collection + (f"?page={page}" if page > 1 else "")
    if one(r'<link rel="canonical" href="([^"]+)"', html) != canonical:
        raise ValueError("Unexpected collection or page")
    total = int(one(r'class="dw-collection-fallback__toolbar">\s*<p>(\d+) products?</p>', html))
    offset = (page - 1) * PAGE_SIZE
    if offset and offset >= total:
        raise Invalid(f"No products on page {page} of this collection ({total} listed)")
    has_next = offset + PAGE_SIZE < total
    current = re.findall(r'<span class="page current">(\d+)</span>', html)
    if ((total > PAGE_SIZE and not current) or any(int(v) != page for v in current)
            or (not has_next and re.search(
                r"""\srel\s*=\s*(?:["'][^"'<>]*\s|["']?)next(?=[\s"'/>])|<a\b[^>]*title=['"]Next""", html, re.I))
            or has_next != (f'href="/collections/{collection}?page={page+1}&dw_native=1" title="Next"' in html)):
        raise ValueError("Pagination and total disagree")
    if not total:
        # Empty collections have a message in place of both cards and directory.
        grid = one(r'class="dw-collection-fallback__grid">(.*?)</div>', html)
        if (grid.strip() != "<p>Sorry, there are no products in this collection.</p>" or current
                or re.search(r"<(?:h[12]|p|div)\b[^>]*>\s*[^<>]*maintenance", html, re.I)
                or re.search(r"""data-dw-initial-position|dw-product-directory__links|grid__item grid-product |"""
                             r"""<a\b[^>]*href=['"]/products/|unavailable|unable to load""", html, re.I)):
            raise ValueError("Inconsistent empty collection")
        return [], dict(total=0, page=1, page_size=PAGE_SIZE, returned=0, next_page=None,
                        partial=False, skipped_count=0, skipped=[], paging_complete=True,
                        note="No products listed. Stock is unknown. " + NOTE)
    directory = one(r'<ul class="dw-product-directory__links">(.*?)</ul>', html)
    # Retain directory slots even when a single link is damaged.
    entries = re.findall(r"<li\b[^>]*>(.*?)</li>", directory, re.S)
    if not re.search(r"<li\b", directory):
        entries = re.findall(r"<a\b[^>]*>.*?</a>", directory, re.S)
    handles, names = [], []
    for entry in entries:
        links = re.findall(r'href="/products/([^"]+)"', entry)
        handles.append(links[0] if len(links) == 1 else "")
        names.append(" ".join(unescape(re.sub("<[^>]+>", "", entry)).split()))
    grid = one(r'class="dw-collection-fallback__grid">(.*?)<ul class="dw-product-directory__links">', html)
    blocks = re.split(r'<div class="grid__item grid-product ', grid)[1:]
    expected = min(total - offset, PAGE_SIZE)
    if len(handles) != expected or len(blocks) > expected:
        raise ValueError("Directory and page size disagree")
    # Match cards to directory positions. A malformed position and the
    # resulting gap describe the same omitted product.
    seen, positions, rows = set(), set(), []
    for card in blocks:
        try:
            position = int(one(r'data-dw-initial-position="(\d+)"', card))
            handle = product_handle(one(r'data-product-handle="([^"]+)"', card))
            if (not 1 <= position <= expected or handle in seen
                    or product_handle(handles[position - 1]) != handle):
                continue
            rows.append(parse_card(card, handle))
            positions.add(position)
            seen.add(handle)
        except ValueError:
            continue
    if not rows:
        raise ValueError("No verifiable cards on a nonempty page")
    skipped = [f"missing or unreadable position {i} ({handle or 'unknown handle'}) {names[i-1]}".strip()
               for i, handle in enumerate(handles, 1) if i not in positions]
    return rows, dict(total=total, page=page, page_size=PAGE_SIZE, returned=len(rows),
                      next_page=page + 1 if has_next else None, partial=bool(skipped),
                      skipped_count=len(skipped), skipped=skipped,
                      note=NOTE,
                      paging_complete=page == 1 and not has_next and not skipped)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("collection", help="collection handle, e.g. hiking-tents")
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    url = BASE + "/"

    def meta():
        return provenance(url, "Dwights Outdoors", licence="No open licence identified.")

    try:
        args = parser.parse_args(argv)
        args.collection = collection_handle(args.collection)
        if not re.fullmatch(HANDLE, args.collection) or not 1 <= args.page <= 1000:
            raise Invalid("Use a collection handle and a page from 1 to 1000")
        url = f"{BASE}/collections/{args.collection}?country=NZ&page={args.page}"
        html = read_source(url)
        rows, info = parse_page(html, args.collection, args.page)
        return result_envelope(rows, dict(meta(), **info))
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if isinstance(exc, nzfetch.UnexpectedReply):
            code = 2 if "HTTP 404" in str(exc) else 6
        return error_envelope(code, str(exc), meta(), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Could not verify Dwights page ({exc})", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print("Dwights NZ page", info["page"], "•", info["returned"], "of", info["total"],
              "listed • next page", info["next_page"] or "none")
        print(info["note"])
        if info["partial"]:
            print("Partial, skipped", info["skipped_count"], ", ".join(info["skipped"]))
        for row in data["results"]:
            print(row["title"], "• available" if row["available"] else "• sold out")
            offer = row["offer_label"] or ""
            if row["original_nzd"]:
                offer += " • original NZD " + row["original_nzd"]
            print("From NZD" if row["from_price"] else "NZD", row["price_nzd"], offer)
            if row["saving_nzd"]:
                print("Listed saving NZD", row["saving_nzd"])
            print(row["url"])
        print(info["source_url"], "retrieved", info["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
