#!/usr/bin/env python3
"""Read Australian cable listings and displayed stock from AusPC Market."""
import argparse
import html
import json
import re
import sys
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from html.parser import HTMLParser
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

ROOT = "https://www.auspcmarket.com.au/"
NOTE = ("AUD including GST. No update date. Stock is a displayed counter only, may be capped or stale. "
        "No availability or dispatch guarantee. Offer validity dates lack a stated zone.")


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


PRODUCT = r"[a-z0-9-]{1,110}/[1-9]\d{0,7}-[a-z0-9-]{1,180}\.html"


class PageMarkers(HTMLParser):
    """Count sheets independently of row parsing and collect all declared next links."""

    def __init__(self, page):
        super().__init__()
        self.next_links = set()
        self.sheets = 0
        self.feed(page)
        self.close()

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        if tag in ("link", "a") and "next" in (fields.get("rel") or "").lower().split():
            self.next_links.add(fields.get("href"))
        if "data-sheet" in (fields.get("class") or "").split():
            self.sheets += 1


def listing(card):
    path, name = one(r'<h2 class="h3 product-title"><a href="([^"]+)"[^>]*>(.*?)</a></h2>', card)
    sku = plain(one(r'<div class="v2-sku">SKU: ([^<]+)</div>', card))
    price = one(r'<span class="price" aria-label="Price">\s*\$(\d+\.\d\d)\s*</span>', card)
    require('<span class="v2-gst">inc GST</span>' in card and name and sku and
            path.startswith(ROOT) and re.fullmatch(PRODUCT, path[len(ROOT):]) and Decimal(price) > 0,
            "Unverified item or currency")
    return dict(name=plain(name), sku=sku, price_aud=price, url=path)


def category(page, url, number, name):
    ranges = re.findall(r"Showing (\d+)-(\d+) of (\d+) item\(s\)", page)
    require(len(ranges) == 2 and ranges[0] == ranges[1], "Missing or inconsistent item ranges")
    first, last, total = map(int, ranges[0])
    cards = re.findall(r'<article class="product-miniature [^>]+>(.*?)</article>', page, re.S)
    require(first == (number - 1) * 12 + 1 and first <= last == min(total, number * 12) and
            len(cards) == last - first + 1 == page.count("<article"), "Incomplete or repeated results")
    links = PageMarkers(page).next_links
    expected = url.split("?")[0] + f"?page={number + 1}"
    require(links == ({expected} if last < total else set()) and
            empty_page.next_page(page) == (expected if last < total else None), "Paging link mismatch")
    rows = [listing(card) for card in cards]
    require(len({r["sku"] for r in rows}) == len(rows), "Repeated SKU")
    return rows, dict(category=name, first=first, last=last, total=total, page=number, returned=len(rows),
                      paging_complete=last == total, partial=len(rows) < total,
                      next_page=number + 1 if last < total else None)


def detail(page, url, name):
    data = empty_page.no_error(json.loads(one(r'<script[^>]+ld\+json[^>]*>(\s*\{[^<]*?"@type":\s*"Product"[^<]*?)</script>', page)))
    offer = data["offers"]
    sku = plain(one(r'<div class="product-reference">\s*<label[^>]*>\s*Reference\s*</label>\s*'
                    r'<span>([^<]+)</span>', page))
    require(sku and sku == data["sku"] == offer["sku"] and name == plain(data["name"]) and
            offer["url"] == url and offer["@type"] == "Offer", "Product identity mismatch")
    price = one(r"""class='current-price-value' content="[^"]+">\s*\$(\d+\.\d\d)\s*</span>""", page)
    require(offer["priceCurrency"] == "AUD" and Decimal(price) == Decimal(offer["price"]) > 0 and
            re.search(r'class="tax-shipping-delivery-label">\s*inc GST\b', page), "Price or GST conflict")
    until = offer["priceValidUntil"]
    require(date.fromisoformat(until) >= datetime.now(timezone.utc).date(), "Expired offer")
    counts = re.findall(r'<label class="label">In stock</label>\s*<span data-stock="(\d+)"[^>]*>'
                        r'(\d+) Items?</span>', page)
    stock = offer["availability"].split("/")[-1]
    require(stock in ("InStock", "OutOfStock", "BackOrder", "PreOrder") and
            len(counts) == page.count("data-stock=") == page.count(">In stock</label>") <= 1, "Unverified stock format")
    count = None
    if counts:
        raw, visible = counts[0]
        require(raw == visible and int(raw) > 0 and stock == "InStock", "Conflicting stock")
        count = int(visible)
    sheets = re.findall(r'''<dl class=(?:"data-sheet"|'data-sheet')>(.*?)</dl>''', page, re.S)
    require(len(sheets) == PageMarkers(page).sheets, "Incomplete data sheet")
    features = []
    for table in sheets:
        pairs = re.findall(r'<dt class="name">([^<]+)</dt>\s*<dd class="value">([^<]+)</dd>', table)
        require(len(pairs) == table.count("<dt") == table.count("<dd") and pairs, "Changed data sheet")
        for key, raw in pairs:
            field = dict(label=plain(key), value=plain(raw))
            require(field["label"] and field["value"], "Blank data sheet field")
            if field not in features:
                features.append(field)
    row = dict(name=name, sku=sku, price_aud=price, price_valid_until=until, url=url, availability=stock,
               listed_items=count, data_sheet=features or None)
    return [row], dict(total=1, returned=1, paging_complete=True)


def parse(page, url, number):
    require("</html>" in page and one(r'<link rel="canonical" href="([^"]+)"', page) == url,
            "Incomplete or redirected page")
    # Later category pages omit the heading. The verified canonical path identifies them.
    name = (plain(one(r'<h1 class="h1">(.*?)</h1>', page)) if number == 1 else
            url[len(ROOT):].split("?")[0])
    require(name, "Missing title")
    rows, info = detail(page, url, name) if url.endswith(".html") else category(page, url, number, name)
    return rows, dict(info, latest_data=None, note=NOTE)


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("path", help="Category path or product URL from AusPC Market")
    parser.add_argument("--page", type=int, help="Category page number, starting at 1")
    parser.add_argument("--json", action="store_true")
    url = ROOT
    retry = None

    def metadata():
        return provenance(url, "AusPC Market", licence="No open data licence identified.")

    try:
        args = parser.parse_args(argv)
        path = args.path.removeprefix(ROOT)
        if re.fullmatch(r"[1-9]\d{0,6}-[a-z0-9-]{1,106}", path):
            if args.page is not None and not 1 <= args.page <= 999:
                raise InputError("Page must be between 1 and 999")
            url += path + (f"?page={args.page}" if args.page and args.page > 1 else "")
        elif re.fullmatch(PRODUCT, path) and args.page is None:
            url += path
        else:
            raise InputError("Supply the clean category path or product link. Only categories accept --page.")
        page = nzfetch.fetch_text(url, allowed_hosts={"www.auspcmarket.com.au"}, timeout=14, max_bytes=2_000_000, same_page=True)
        rows, info = parse(page, url, args.page or 1)
        doc = result_envelope(rows, dict(metadata(), **info))
        code = 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        retry = exc.retry_after
        if isinstance(exc, nzfetch.Blocked):
            code, message = 4, f"network error: blocked: {exc}"
        elif exc.status == 404 and not exc.limited:
            code, message = 2, "AusPC Market listing not found (HTTP 404)"
        elif isinstance(exc, (nzfetch.UnexpectedReply, nzfetch.ResponseTooLarge)):
            code, message = 6, f"Unexpected response: {exc}"
        else:
            code, message = 5, f"network error: {exc}"
    except (ValueError, KeyError, TypeError, InvalidOperation, AttributeError, RecursionError) as exc:
        code, message = 6, f"Cannot verify AusPC Market listing: {exc}"
    if code:
        doc = error_envelope(code, message, metadata(), retry_after=retry)
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif code:
        print(f"Error: {message} ({url})", file=sys.stderr)
    else:
        meta = doc["meta"]
        print(f"{url} • {meta['retrieved_at']} • {NOTE}")
        if "category" in meta:
            print(meta["category"], f"{meta['first']}-{meta['last']} of {meta['total']}",
                  "next page " + str(meta["next_page"]) if meta["next_page"] else "last page")
        for r in rows:
            print(r["sku"], r["name"], "AUD", r["price_aud"], r["url"])
            if "availability" in r:
                print("Price valid until", r["price_valid_until"], r["availability"],
                      "listed items", r["listed_items"] or "unknown")
                if not r["data_sheet"]:
                    print("Data sheet unknown")
                for field in r["data_sheet"] or []:
                    print(field["label"], field["value"])
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
