#!/usr/bin/env python3
"""Read Bathware Direct Australia sale collection prices and stock labels."""
import argparse
import html
from html.parser import HTMLParser
import json
import re
import sys
from urllib.parse import parse_qs, urlsplit
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

HOST = "www.bathwaredirect.com.au"
BASE = "https://" + HOST
PATH = "/collections/sale"
ROOT = BASE + PATH
NOTE = ("Undated AUD sale collection. GST included, delivery excluded. "
        "Stock labels and prices apply to listings. Selected options and current stock unverified.")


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


def card_body(block):
    # Splitting at the next product also captures intervening promotions.
    # Stop at the closing div for this product, accounting for nested divs.
    depth = 1
    for tag in re.finditer(r"</?div\b[^>]*>", block, re.I):
        depth += -1 if tag[0].startswith("</") else 1
        if depth == 0:
            return block[:tag.start()]
    raise ValueError("Incomplete product card")


def card(block):
    path, title = one(r'<a href="(/products/[a-z0-9_-]+)" class="product-item__title [^"]+">([^<]+)</a>', block)
    vendor = one(r'<a class="product-item__vendor [^"]+"[^>]*>([^<]+)</a>', block)
    stock = one(r'<span class="product-item__inventory [^"]+">([^<]+)</span>', block)
    require(plain(title) and plain(vendor) and plain(stock), "Empty sale field")
    price = one(r'<div class="product-item__price-list price-list">(.*?)</div>', block)
    require(not re.search(r"<(?!/?span\b)", price), "Unexpected price markup")
    money = r"\$([0-9]{1,3}(?:,[0-9]{3})*\.[0-9]{2})"
    match = re.fullmatch(r"Sale price (From )?" + money + r" Regular price " + money, plain(price))
    require(match, "Missing or unfamiliar sale price")
    start, sale, regular = match.groups()
    sale, regular = sale.replace(",", ""), regular.replace(",", "")
    require(0 < int(sale.replace(".", "")) < int(regular.replace(".", "")), "Check listed prices")
    badges = re.findall(r'<span class="product-label product-label--on-sale">([^<]+)</span>', block)
    saving = plain(badges[0]) if len(badges) == 1 else None
    return dict(saving_label=saving, title=plain(title), brand=plain(vendor), price_aud=sale, from_price=bool(start),
                regular_aud=regular, stock_label=plain(stock), url=BASE + path)


def page_url(number):
    return ROOT if number == 1 else f"{ROOT}?page={number}"


class SaleVisibility(HTMLParser):
    """Track hidden ancestors without counting collapsed filters beside the listing."""
    def __init__(self):
        super().__init__()
        self.stack = []

    def handle_starttag(self, tag, attrs):
        if tag in {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}:
            return
        fields = dict(attrs)
        hidden = ("hidden" in fields or fields.get("aria-hidden") == "true"
                  or re.search(r"display\s*:\s*none|visibility\s*:\s*hidden", fields.get("style") or "", re.I))
        self.stack.append((tag, bool(hidden)))
        if tag == "h1" or "empty-state__heading" in (fields.get("class") or "").split():
            require(not any(flag for _, flag in self.stack), "Hidden sale heading")

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        if data.strip() == "This collection is empty" or "Showing " in data:
            require(not any(hidden for _, hidden in self.stack), "Hidden sale notice or count")


def parse(page, number):
    page = visible_html(page, keep_scripts=True, prices=True)
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    require("</html>" in page and "\ufffd" not in page and
            one(r'<link rel="canonical" href="([^"]+)"', page) == page_url(number),
            "Wrong or truncated sale page")
    require(json.loads(one(r'Shopify.currency = (\{[^}]+\});', page))["active"] == "AUD", "Not AUD")
    main = one(r"<main\b[^>]*>(.*?)</main>", page)
    main = re.sub(r"<(script|style|template)\b.*?</\1>", "", main, flags=re.I | re.S)
    empty_panel = '<p class="empty-state__description">This collection is empty</p>' in main
    if empty_panel:
        panel = one(r'<div class="collection"><div class="empty-state">(.*?)</div>\s*</div></div>', main)
        require(plain(panel) == "Sale This collection is empty Go to Homepage"
                and one(r'<p class="empty-state__heading heading h1">(.*?)</p>', panel) == "Sale"
                and not re.search(r"Showing |<h1\b", main, re.I), "Contradictory empty panel")
        total = 0
    else:
        require(one(r'<h1 class="collection__title [^"]+">(.*?)</h1>', main) == "Sale", "Unexpected sale collection")
        counts = re.findall(r"Showing (\d+) - (\d+) of (\d+) products", main)
        require(counts and len(set(counts)) == 1, "Missing or conflicting sale count")
        first, last, total = map(int, counts[0])
        if not total:
            require(first in (0, 1) and last == 0, "Invalid zero range")
    if not total:
        visibility = SaleVisibility()
        visibility.feed(main)
        visibility.close()
        require(not re.search(r"""rel\s*=\s*['"]?next\b""", page, re.I)
                and not re.search(r"product-item|/products/|unavailable|maintenance|unable to load", main, re.I),
                "Contradictory empty sale")
        if number > 1:
            raise InputError("Page outside the sale listings")
        return [], dict(page=number, returned=0, total=0, next_page=None, paging_finished=True,
                        partial=False, all_results_returned=True, latest_data=None, skipped=[], skipped_count=0,
                        note="No sale products listed. Availability unknown. " + NOTE)
    offset = 24 * (number - 1)
    require(first == offset + 1 and last == min(total, offset + 24) and first <= last, "Wrong sale range")
    next_page = number + 1 if last < total else None
    links = re.findall(r'<link rel="next" href="([^"]+)"', page)
    require(links == ([f"{PATH}?page={next_page}"] if next_page else []), "Unknown pagination")
    blocks = main.split('class="product-item product-item--vertical ')[1:]
    require(len(blocks) == last - offset and main.count('class="product-item__title ') <= len(blocks),
            "Missing or extra listings")
    rows, skipped, seen = [], [], set()
    for pos, block in enumerate(blocks, 1):
        try:
            block = card_body(block)
            row = card(block)
            if row["url"] in seen:
                raise ValueError("Repeated listing")
            seen.add(row["url"])
            rows.append(row)
        except ValueError as exc:
            name = re.search(r'class="product-item__title [^"]+">([^<]+)</a>', block)
            handle = re.search(r'href="/products/([a-z0-9_-]+)"', block)
            label = plain(name[1]) if name else handle[1] if handle else "unknown product"
            skipped.append(f"Card {pos} {label} ({exc})")
    if not rows:
        raise ValueError("No readable product cards")
    return rows, dict(page=number, returned=len(rows), total=total, next_page=next_page,
                      paging_finished=next_page is None, partial=bool(skipped), all_results_returned=len(rows) == total,
                      latest_data=None, skipped=skipped, skipped_count=len(skipped),
                      note=NOTE + (f" Partial page. Skipped {len(skipped)}: " + ", ".join(skipped) if skipped else ""))


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, allowed_hosts={HOST}, timeout=12, max_bytes=3_000_000)
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.netloc.lower() != requested.netloc.lower()
            or actual.path.rstrip("/") != requested.path.rstrip("/")
            or parse_qs(actual.query, keep_blank_values=True) != parse_qs(requested.query, keep_blank_values=True)):
        raise ValueError("Unexpected redirect. Requested path or parameters changed.")
    return body.decode("utf-8", "replace")


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--page", type=int, default=1, help="Sale collection page from 1")
    parser.add_argument("--json", action="store_true")
    url = ROOT
    retry = None

    def metadata():
        return provenance(url, "Bathware Direct")

    try:
        args = parser.parse_args(argv)
        if not 1 <= args.page <= 999:
            raise InputError("Use a page number from 1 to 999")
        url = page_url(args.page)
        page = fetch(url)
        rows, info = parse(page, args.page)
        doc = result_envelope(rows, dict(metadata(), **info))
        code = 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        retry = exc.retry_after
        if isinstance(exc, nzfetch.Blocked):
            code, message = 4, f"network error: blocked: {exc}"
        elif exc.status == 404 and not exc.limited:
            code, message = 2, "Bathware Direct sale page not found (HTTP 404)"
        elif isinstance(exc, (nzfetch.UnexpectedReply, nzfetch.ResponseTooLarge)):
            code, message = 6, f"Unexpected response: {exc}"
        else:
            code, message = 5, f"network error: {exc}"
    except (ValueError, KeyError, TypeError, RecursionError) as exc:
        code, message = 6, f"Cannot verify Bathware Direct sale page: {exc}"
    if code:
        doc = error_envelope(code, message, metadata(), retry_after=retry)
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif code:
        print(f"Error: {message} ({url})", file=sys.stderr)
    else:
        meta = doc["meta"]
        print(f"{url} • {meta['retrieved_at']} • {meta['note']}")
        print(f"Page {meta['page']} | {len(rows)} of {meta['total']} | next {meta['next_page'] or 'none'}")
        for r in rows:
            qualifier = "from " if r["from_price"] else ""
            print(f"{r['brand']} | {r['title']} | {r['url']}")
            if r["saving_label"]:
                print(" ", r["saving_label"])
            print(f"  {qualifier}AUD {r['price_aud']} | regular AUD {r['regular_aud']} | {r['stock_label']}")
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
