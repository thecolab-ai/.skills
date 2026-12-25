#!/usr/bin/env python3
"""Read one public catalogue page of Atdec Australia mount prices."""
import argparse
from collections import Counter
from decimal import Decimal
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "atdec.com.au"
BASE = f"https://{HOST}/"
OWNER = "Atdec Pty Ltd"
PAGE_SIZE = 12
CARD_LINK = r'<h3 class="card-title">\s*<a href="([^"]+)"[^>]*>'
CARD_TITLE = CARD_LINK + r'([^<]+)</a>'
NOTE = ("AUD including tax. Price date unknown. Catalogue prices only. Options may change the price. "
        "Stock, shipping and fit unknown.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


class CatalogueHTML(HTMLParser):
    """Keep the catalogue markup, excluding comments and explicitly hidden content."""

    VOID = set("area base br col embed hr img input link meta param source track wbr".split())

    def __init__(self):
        super().__init__()
        self.parts = []
        self.hidden = []

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        if (self.hidden or tag in {"script", "style", "template", "noscript"} or "hidden" in fields
                or re.search(r"(?:display\s*:\s*none|visibility\s*:\s*hidden)\b", fields.get("style") or "", re.I)):
            if tag not in self.VOID:
                self.hidden.append(tag)
            return
        if tag == "a":
            # Only actual, unambiguous link attributes can identify products or pages.
            counts = Counter(name for name, _ in attrs)
            attributes = "".join(
                f' {name}="{html.escape(fields[name])}"'
                for name in ("href", "data-page-number", "data-total-products")
                if counts[name] == 1 and fields[name]
            )
            self.parts.append(f"<a{attributes}>")
        else:
            self.parts.append(self.get_starttag_text())

    def handle_endtag(self, tag):
        if self.hidden:
            if tag == self.hidden[-1]:
                self.hidden.pop()
        elif tag not in self.VOID:
            self.parts.append(f"</{tag}>")

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(html.escape(data, quote=False))


def require(ok, message):
    if not ok:
        raise ValueError(message)


def one(pattern, text):
    matches = re.findall(pattern, text, re.S)
    require(len(matches) == 1, "Missing or ambiguous field")
    return matches[0]


def fetch(url):
    return nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=20, max_bytes=800000, same_page=True)


def card_data(card, pos):
    attrs = one(r"<article\b([^>]*)>", card)
    require(one(r'data-position="(\d+)"', attrs) == str(pos), "Unexpected position")
    title = html.unescape(one(r'data-name="([^"]+)"', attrs)).strip()
    url, label = one(CARD_TITLE, card)
    require(title and title == html.unescape(label).strip() and "\ufffd" not in title and
            re.fullmatch(re.escape(BASE) + r"[a-zA-Z0-9_-]+/?", url), "Changed product identity")
    require(not re.search(r"<(?:del|s|strike)\b|line-through", card, re.I), "Crossed out price")
    raw = one(r'data-product-price="\s*(\d+(?:\.\d+)?)\s*"', attrs)
    amount = one(r'<span data-product-price-with-tax class="price price--withTax">\s*'
                 r'\$((?:\d{1,3}(?:,\d{3})*|\d+)\.\d{2})\s*</span>', card).replace(",", "")
    require(Decimal(raw) == Decimal(amount), "Conflicting prices")
    return dict(model=title, price_aud=amount, url=url)


def parse(text, url, page):
    source = text
    catalogue = CatalogueHTML()
    catalogue.feed(text)
    catalogue.close()
    text = "".join(catalogue.parts)
    require(f"<link rel='canonical' href='{url}'" in text and "</html>" in text and
            '<p>No filters applied</p>' in text and 'data-currency-code="AUD"' in text,
            "Unexpected catalogue, currency, filters or incomplete response")
    if "data-total-products" not in text and 'class="productGrid"' not in text and re.search(
            r'<p data-no-products-notification\b[^>]*>\s*There are no products listed under this category\.\s*</p>',
            text):
        empty_page.check(source, region="p[data-no-products-notification]", notice="There are no products listed under this category.")
        require("<article" not in text, "Conflicting empty catalogue")
        if page > 1:
            raise Invalid(f"Page {page} is out of range for this category")
        meta = provenance(url, OWNER, licence="© Atdec Pty Ltd")
        meta.update(total=0, page=1, pages=0, on_page=0, returned=0, next_page=None,
                    paging_finished=True, partial=False, skipped_count=0, skipped=[], currency="AUD",
                    note=NOTE + " No products listed in this category. Stock unknown.")
        return result_envelope([], meta)
    totals = set(map(int, re.findall(r'data-total-products="(\d+)"', text)))
    require(len(totals) == 1, "Missing or conflicting product total")
    total, = totals
    current = one(r'<li class="pagination-item pagination-item--current">(.*?)</li>', text)
    # The aria-label page count only describes the visible window of links.
    number = int(one(r'data-page-number="(\d+)"', current))
    pages = (total + PAGE_SIZE - 1) // PAGE_SIZE
    require(number == page and number <= pages, "Inconsistent page count")
    following = page + 1 if page < pages else None
    links = re.findall(r'<link rel="next" href="([^"]+)"', text)
    require(links == ([url.split("?")[0] + f"?page={following}"] if following else [])
            and bool(empty_page.next_page(source)) == bool(following), "Inconsistent next link")
    grid = one(r'<ul class="productGrid">(.*?)</ul>', text)
    cards = re.findall(r'<li class="product">(.*?)</li>', grid, re.S)
    expected = min(PAGE_SIZE, total - (page - 1) * PAGE_SIZE)
    require(len(cards) == grid.count("<article") == expected, "Incomplete catalogue page")
    rows, skipped = [], []
    # A missing or nested title label cannot clear a duplicate link on another card.
    links = Counter(href.rstrip("/") for card in cards for href in re.findall(CARD_LINK, card))
    for pos, card in enumerate(cards, 1):
        try:
            row = card_data(card, pos)
            require(links[row["url"].rstrip("/")] == 1, "Duplicate product link")
            rows.append(row)
        except ValueError as exc:
            names = re.findall(r'data-name="([^"]+)"', card)
            model = html.unescape(names[0]).strip() if len(names) == 1 else None
            skipped.append(dict(position=pos, model=model, reason=str(exc)))
    require(rows, "No readable products")
    meta = provenance(url, OWNER, licence="© Atdec Pty Ltd")
    meta.update(total=total, page=page, pages=pages, on_page=len(cards), returned=len(rows),
                next_page=following, paging_finished=following is None, partial=bool(skipped),
                skipped_count=len(skipped), skipped=skipped, currency="AUD", note=NOTE)
    return result_envelope(rows, meta)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("mount", choices=("desk", "wall", "floor"))
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    url = BASE
    try:
        args = parser.parse_args(argv)
        if args.page < 1:
            raise Invalid("Page numbers start at 1")
        url += args.mount + "-mounts/"
        if args.page > 1:
            url += f"?page={args.page}"
        return parse(fetch(url), url, args.page)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        code, message = 6, f"Could not verify catalogue page: {exc}"
    return error_envelope(code, message, provenance(url, OWNER))


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(m["source_url"], doc["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, m["source_url"], "retrieved", m["retrieved_at"])
        print(m["note"])
        print("Page", m["page"], "of", m["pages"], "|", m["returned"], "shown of", m["on_page"],
              "on this page |", m["total"], "total | next", m["next_page"] or "none")
        if m["partial"]:
            print("Partial. Skipped", m["skipped"])
        for row in doc["results"]:
            print(row["model"], "AUD " + row["price_aud"], row["url"], sep=" | ")
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
