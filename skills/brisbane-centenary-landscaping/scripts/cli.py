#!/usr/bin/env python3
"""Look up Brisbane, Australia landscape supply prices and stock labels for Centenary mulch, garden soil, sand and rock on the first category page. Shows bag, square metre, cubic metre or tonne prices. No delivery estimates or branch stock."""
import argparse
import html
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

ROOT = "https://centenarylandscaping.com.au/product-category/"
NOTE = ("Undated category listing. AUD inferred from Brisbane store. Stock labels are catalogue metadata. "
        "Current stock by yard, final price, delivery and tax treatment unknown.")
PATHS = {"mulch": "gardening-projects/bark-mulch/", "rock": "construction/bulk-rock-stone/",
         "soil": "gardening-projects/soil-garden-turf/garden-soils/", "sand": "construction/sands/"}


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


class PriceVisibility(HTMLParser):
    """Track enclosing markup, including wrappers outside the product card."""

    def __init__(self):
        super().__init__()
        self.stack = []
        self.listing = False
        self.cards = []
        self.card_depth = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = (attrs.get("class") or "").split()
        style = re.sub(r"\s+", "", (attrs.get("style") or "").lower())
        hidden = (tag in {"s", "del", "strike", "template", "noscript"} or "hidden" in attrs
                  or (attrs.get("aria-hidden") or "").lower() == "true"
                  or {"hidden", "screen-reader-text", "d-none", "line-through"}.intersection(classes)
                  or re.search(r"display:none|visibility:(hidden|collapse)|line-through", style)
                  or re.search(r"(?:^|;)opacity:[+-]?(?:0+(?:\.0+)?|\.0+)%?(?:!important)?(?:;|$)", style))
        if tag not in {"area", "base", "br", "col", "embed", "hr", "img", "input", "link",
                       "meta", "param", "source", "track", "wbr"}:
            self.stack.append((tag, bool(hidden)))
        if "v26-count" in classes:
            self.listing = True
        if self.listing and attrs.get("data-elementor-type") == "loop-item":
            self.card_depth = None
            if "type-product" in classes:
                self.card_depth = len(self.stack)
                self.cards.append([])
        if self.card_depth is not None and tag == "p" and "price" in classes:
            self.cards[-1].append(not any(flag for _, flag in self.stack))

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                if self.card_depth is not None and i < self.card_depth:
                    self.card_depth = None
                break


def card(block):
    classes = one(r'^.*?class="([^"]+)"', block).split()
    stock, = [s for s in classes if s in ("instock", "outofstock", "onbackorder")]
    link, name = one(r'<h3 class="product_title [^"]*"><a [^>]*href="([^"]+)"[^>]*>(.*?)</a></h3>', block)
    require(plain(name) and re.fullmatch(r"https://centenarylandscaping\.com\.au/product/[a-z0-9-]+/", link),
            "Changed product name or link")
    pricing = one(r'<p class="price">(.*?)</p>', block)
    match = re.fullmatch(
        r'\s*<span class="woocommerce-Price-amount amount"><bdi>'
        r'<span class="woocommerce-Price-currencySymbol"(?: translate="no" dir="auto")?>\$</span>'
        r'([0-9]+|[1-9][0-9]{0,2}(?:,[0-9]{3})+)(\.[0-9]{2})</bdi></span>\s*'
        r'<small class="woocommerce-price-suffix">([^<>]*(?:<sup>[23]</sup>)?)</small>\s*',
        html.unescape(pricing))
    require(match, "Missing, qualified or malformed listing price")
    dollars, cents, suffix = match.groups()
    amount = dollars.replace(",", "") + cents
    require(float(amount) > 0, "Invalid listing price")
    unit = plain(suffix.replace("<sup>3</sup>", "³").replace("<sup>2</sup>", "²")).removeprefix("/").strip()
    require(unit in ("m²", "m³", "Tonne", "Bag"), "Unsupported price unit")
    return dict(name=plain(name), price=amount, unit=unit, stock_label=stock, url=link)


def parse(page, url, category):
    require("</html>" in page and "\ufffd" not in page and
            one(r'<link rel="canonical" href="([^"]+)"', page) == url, "Page not confirmed or truncated")
    total = int(one(r'class="v26-count">(\d+) <span>products</span>', page))
    listing = page.split('class="v26-count">')[1]
    links = re.findall(r'data-next-page="([^"]+)"', listing)
    expected = ROOT + PATHS[category] + "page/2/"
    bounds = re.findall(r'data-page="(\d+)" data-max-page="(\d+)"', listing)
    empty_page.loaded(page)
    if total > 20:
        require(bounds == [("1", str((total+19)//20))] and links == [expected],
                "Pagination disagrees with total")
    else:
        require(not links and not bounds, "Unexpected paging controls")
        empty_page.whole_list(page)
    if not total:
        empty_page.check(page, region=".v26-count", notice="0 products")
    # Additional loops after the catalogue can contain articles rather than products.
    blocks = [b for b in listing.split('data-elementor-type="loop-item"')[1:]
              if "type-product" in b.partition(">")[0].split()]
    visibility = PriceVisibility()
    visibility.feed(page)
    visibility.close()
    require(len(blocks) == min(total, 20) == len(visibility.cards), "Missing or unexpected price cards")
    rows, skipped = [], []
    for index, (block, prices) in enumerate(zip(blocks, visibility.cards), 1):
        try:
            require(prices == [True], "Missing, hidden or ambiguous price")
            rows.append(card(block))
        except ValueError:
            heading = re.search(r'<h3 class="product_title [^"]*">(.*?)</h3>', block, re.S)
            name = plain(heading.group(1)) if heading else ""
            skipped.append(name or f"Listing {index}")
    require(rows or total == 0, "No readable products with a visible, unqualified price")
    require(len({r["url"] for r in rows}) == len(rows), "Repeated product")
    return rows, dict(latest_data=None, category=category, currency="AUD", page=1, total=total,
                      returned=len(rows), omitted=total - len(rows), next_page=None,
                      paging_finished=len(blocks) == total, partial=len(rows) < total, skipped=skipped,
                      note=NOTE + (" No products listed in this category. Stock unknown." if not total else "") + (" Partial results. Some first-page listings could not be verified." if skipped else ""))


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("category", choices=sorted(PATHS))
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    url = ROOT
    retry = None

    def metadata():
        return provenance(url, "Centenary Landscaping Supplies", licence="No open data licence identified.")

    try:
        args = parser.parse_args(argv)
        if args.page != 1:
            raise InputError("Only the first page is supported")
        url += PATHS[args.category]
        page = nzfetch.fetch_text(url, allowed_hosts={"centenarylandscaping.com.au"}, timeout=14, max_bytes=2_500_000, same_page=True)
        rows, info = parse(page, url, args.category)
        doc = result_envelope(rows, dict(metadata(), **info))
        code = 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        retry = exc.retry_after
        if isinstance(exc, nzfetch.Blocked):
            code, message = 4, f"network error: blocked: {exc}"
        elif exc.status == 404 and not exc.limited:
            code, message = 2, "Centenary category not found (HTTP 404)"
        elif isinstance(exc, (nzfetch.UnexpectedReply, nzfetch.ResponseTooLarge)):
            code, message = 6, f"Unexpected response: {exc}"
        else:
            code, message = 5, f"network error: {exc}"
    except (ValueError, KeyError, TypeError, RecursionError) as exc:
        code, message = 6, f"Cannot verify Centenary category: {exc}"
    if code:
        doc = error_envelope(code, message, metadata(), retry_after=retry)
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif code:
        print(f"Error: {message} ({url})", file=sys.stderr)
    else:
        meta = doc["meta"]
        print(f"{url} • {meta['retrieved_at']} • {meta['note']}")
        print(f"Page {meta['page']} | {len(rows)} of {meta['total']} | {meta['omitted']} omitted (first page only)")
        if meta["skipped"]:
            print("Skipped:", ", ".join(meta["skipped"]))
        for r in rows:
            print(f"{r['name']} | AUD {r['price']} per {r['unit']} | {r['stock_label']} | {r['url']}")
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
