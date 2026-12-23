#!/usr/bin/env python3
"""Read one Tool Kit Depot Australia Instant Bonus Deals page."""
import argparse
import html
import json
import re
import sys
from decimal import Decimal
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

SITE = "https://toolkitdepot.com.au/"
ROOT = SITE + "instant-bonus-deals/"
NOTE = ("One page only. Guest prices including tax. Price dates, offer validity, bonus "
        "eligibility and local stock unknown. Only explicit Sale or Clearance labels shown.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def one(pattern, body):
    values = re.findall(pattern, body, re.S)
    require(len(values) == 1, "Missing or repeated listing field")
    return values[0]


def plain(text):
    return " ".join(html.unescape(text).split())


def url_for(page):
    return ROOT if page == 1 else ROOT + "?page=" + str(page)


def paging(text, page):
    canonical = one(r"""<link rel=['"]canonical['"] href=['"]([^'"]+)['"]""", text)
    require(html.unescape(canonical) == url_for(page), "Page unavailable or redirected")
    current = re.findall(r'pagination-item--current">\s*<a [^>]+>(\d+)</a>', text)
    links = re.findall(r'<link rel="(prev|next)" href="([^"]+)"', text)
    if not current:
        require(page == 1 and not links and "pagination-link" not in text, "Missing page number")
        return None
    require(current == [str(page)], "Wrong page")
    nav = {key: html.unescape(url) for key, url in links}
    require(len(nav) == len(links) and bool(nav), "Ambiguous paging")
    for key, offset in (("prev", -1), ("next", 1)):
        present = "pagination-item--" + key in text
        require(present == (key in nav), "Missing page link")
        if present:
            require(nav[key] == ROOT + "?page=" + str(page + offset), "Unexpected page URL")
    require(("prev" in nav) == (page > 1), "Missing preceding page")
    return page + 1 if "next" in nav else None


def offer(card, product):
    url, raw = one(r'<h3 class="card-title--custom">\s*<a href="([^"]+)">([^<]+)</a>', card)
    sku = plain(one(r'<p class="card-sku">([^<]+)</p>', card))
    require(product["@type"] == "Product" and sku and plain(raw) and plain(product["name"]) in {plain(raw), "Order In - " + plain(raw)}
            and product["url"] == url and re.fullmatch(re.escape(SITE) + r"[a-z0-9_-]+/", url),
            "Product name or URL mismatch")
    price = one(r'data-product-price-with-tax [^>]+>\s*<sup>\$</sup><span>(\d+\.\d\d)</span>', card)
    data = product["offers"]
    require(data["@type"] == "Offer" and data["priceCurrency"] == "AUD"
            and re.fullmatch(r"\d+(?:\.\d{1,2})?", data["price"])
            and Decimal(data["price"]) == Decimal(price) > 0, "Inconsistent guest price")
    was = badge = None
    if "sale-price-icon" in card or "data-product-non-sale-price-with-tax" in card or "price-now-label" in card:
        badge = plain(one(r'<span class="sale-price-icon[^"]*">([^<]+)</span>', card))
        was = one(r'data-product-non-sale-price-with-tax [^>]+>\s*<sup>\$</sup><span>(\d+\.\d\d)</span>', card)
        require(badge in {"Clearance", "Sale"} and Decimal(was) > Decimal(price), "Unexpected sale price")
    return dict(title=plain(product["name"]), sku=sku, url=url, price_aud=price, was_aud=was, label=badge)


def parse(text, page):
    require("</html>" in text and 'data-currency-code="AUD"' in text and "\ufffd" not in text,
            "Incomplete or unexpected page")
    following = paging(text, page)
    lists = []
    for script in re.findall(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', text, re.S):
        doc = json.loads(script)
        if isinstance(doc, dict) and doc.get("@type") == "ItemList" and doc.get("name") == "Instant Bonus Deals":
            lists.append(doc)
    require(len(lists) == 1, "Missing deals list")
    items = lists[0]["itemListElement"]
    count = int(one(r'<div class="actionBar-container-item">\s*(\d+) Item\(s\)', text))
    cards = re.findall(r'<article\s+class="card\s+card-product\s*".*?</article>', text, re.S)
    require(isinstance(items, list) and count and len(items) == lists[0]["numberOfItems"] == count == len(cards)
            == text.count('class="card-sku"'), "Incomplete deal cards")
    results = []
    for position, (card, row) in enumerate(zip(cards, items), 1):
        require(row["position"] == position, "Missing listing position")
        results.append(offer(card, row["item"]))
    require(len({r["sku"] for r in results}) == count, "Repeated listing")
    return results, following


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    url = ROOT
    retry = None

    def metadata():
        return provenance(url, "Blackwoods Tool Kit Depot", licence="Personal use only.")

    try:
        page = parser.parse_args(argv).page
        if not 1 <= page <= 999:
            raise InputError("Use a page number from 1 to 999")
        url = url_for(page)
        text = nzfetch.fetch_text(url, allowed_hosts={"toolkitdepot.com.au"}, timeout=12, max_bytes=3_000_000)
        rows, following = parse(text, page)
        meta = dict(metadata(), page=page, next_page=following, page_total=len(rows),
                    total=len(rows) if page == 1 and not following else None,
                    paging_complete=following is None, latest_data=None, note=NOTE)
        doc = result_envelope(rows, meta)
        code = 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        retry = exc.retry_after
        if isinstance(exc, nzfetch.Blocked):
            code, message = 4, f"network error: blocked: {exc}"
        elif isinstance(exc, (nzfetch.UnexpectedReply, nzfetch.ResponseTooLarge)):
            code, message = 6, f"Invalid response: {exc}"
        else:
            code, message = 5, f"network error: {exc}"
    except (ValueError, KeyError, TypeError, RecursionError) as exc:
        code, message = 6, f"Unexpected Tool Kit Depot listing: {exc}"
    if code:
        doc = error_envelope(code, message, metadata(), retry_after=retry)
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif code:
        print(f"Error: {message} ({url})", file=sys.stderr)
    else:
        print(f"{url} • {meta['retrieved_at']} • {NOTE}")
        print(f"Page {page} • {len(rows)} items here • total {meta['total'] or 'unknown'} • next {following or 'none'}")
        for r in rows:
            sale = f" • {r['label']} (was AUD {r['was_aud']})" if r["label"] else ""
            print(f"{r['sku']} • {r['title']} • AUD {r['price_aud']}{sale}\n{r['url']}")
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
