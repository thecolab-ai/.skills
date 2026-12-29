#!/usr/bin/env python3
"""Read Ergohuman Australia chair prices and the dimensions on one chair page."""
import argparse
from datetime import datetime, timezone
from decimal import Decimal
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

HOST = "www.ergohuman.com.au"
BASE = f"https://{HOST}/"
RANGES = {
    "ultra": "ergohuman-2-ultra-office-chair",
    "gaming": "ergohuman-ultra-gaming-chairs",
    "elite": "ergohuman-2-elite-mark-ii-office-chair",
    "luxury": "ergohuman-2-luxury-se-office-chair",
}
SLUG = r"ergohuman-[a-z0-9-]+"
NOTE = ("AUD including GST. Listed prices only. Options and shipping excluded. Range labels only, "
        "postcode stock unknown. Dates indicate page revisions. Price effective date unknown.")
PAGED = re.compile(r"""\brel\s*=\s*(?:["'](?:[^"']*\s)?)?(?:next|prev)(?=[\s"'>/])""", re.I)


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def plain(text):
    """Normalise copied IDs while preserving distinct hyphenated identifiers."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    text = re.sub("[-\u2010-\u2015\u2212]", "-", text).casefold().strip()
    return re.sub(r"\s*-\s*|\s+", "-", text)


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=20, max_bytes=1_000_000)
    target = urlsplit(final)
    if (target.scheme != "https" or target.netloc.lower().removesuffix(":443") != HOST or target.query
            or target.path.removesuffix("/") != urlsplit(url).path.removesuffix("/")):
        raise ValueError("Redirected to a different source page")
    return body.decode("utf-8", "replace")


def revision(page, url):
    require(f'rel="canonical" href="{url}"' in page and "</html>" in page and
            not PAGED.search(page), "Changed, paged or truncated source")
    require("Australian dollars and include GST" in page, "Unverified pricing basis")
    stamps = {datetime.fromisoformat(x) for x in re.findall(r'property="article:modified_time" content="([^"]+)"', page)}
    stamp, = stamps
    require(stamp.tzinfo and stamp <= datetime.now(timezone.utc), "Invalid page modification time")
    return stamp.isoformat()


def prices(fragment):
    # WooCommerce repeats both prices in accessible text. Require agreement
    # with the displayed amounts before using the inserted price.
    if "<del" in fragment:
        sale = re.fullmatch(
            r'<del aria-hidden="true">(.*?)</del>\s*'
            r'<span class="screen-reader-text">Original price was: ([^<]+)\.</span>\s*'
            r'<ins aria-hidden="true">(.*?)</ins>\s*'
            r'<span class="screen-reader-text">Current price is: ([^<]+)\.</span>'
            r'\s*(?:<small></small>)?\s*(?:</span>)?\s*', fragment.strip(), re.S)
        require(sale, "Unverified chair discount")
        old, old_label, current, current_label = sale.groups()
        amounts = []
        for markup, label in ((old, old_label), (current, current_label)):
            require(not re.search(r"<(?!/?(?:span|bdi)\b)|hidden|display\s*:\s*none|line-through", markup, re.I),
                    "Unexpected sale price markup")
            value = single_price(markup)
            require(html.unescape(label) == clean(markup).replace("$ ", "$"), "Conflicting sale label")
            amounts.append(value)
        require(Decimal(amounts[0]) > Decimal(amounts[1]) > 0, "Invalid discount")
        return amounts[1], amounts[0]
    return single_price(fragment), None


def single_price(fragment):
    require(not re.search(r"<(?:s|strike|del)\b|line-through", fragment, re.I), "Multiple or withdrawn prices")
    match = re.fullmatch(r"\$ ((?:\d{1,3}(?:,\d{3})*|\d+)\.\d\d)", clean(fragment))
    require(match, "Missing or ambiguous chair price")
    return match[1].replace(",", "")


class StockBadge(HTMLParser):
    """Only read a visible badge inside this card's outer div."""

    def __init__(self, card):
        super().__init__()
        self.stack = []
        self.done = False
        self.parts = None
        self.label = None
        # The split at the next card can leave footer markup after this one.
        self.feed('<div class="jl-wc-col ' + card)
        self.close()

    def handle_starttag(self, tag, attrs):
        if self.done or tag in "area base br col embed hr img input link meta param source track wbr".split():
            return
        attrs = dict(attrs)
        hidden = (tag in ("template", "noscript") or "hidden" in attrs or attrs.get("aria-hidden") == "true"
                  or re.search(r"display\s*:\s*none|visibility\s*:\s*hidden", attrs.get("style") or "", re.I))
        self.stack.append((tag, hidden))
        if tag == "span" and "custom-out-of-stock-badge" in (attrs.get("class") or "").split():
            self.parts = []
            self.depth = len(self.stack)

    def handle_data(self, data):
        if self.parts is not None and not any(hidden for _, hidden in self.stack):
            self.parts.append(data)

    def handle_endtag(self, tag):
        if not self.stack or self.stack[-1][0] != tag:
            return
        if self.parts is not None and len(self.stack) == self.depth:
            if " ".join(" ".join(self.parts).split()) == "Out of Stock":
                self.label = "Out of Stock"
            self.parts = None
        self.stack.pop()
        self.done = not self.stack


def listing(page, url):
    page = visible_html(page)
    stamp = revision(page, url)
    page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.S | re.I)
    (attrs, count), = re.findall(r'<p class="eh-result-count"([^>]*)>(\d+) products?</p>', page)
    require(not re.search(r"\bhidden\b|display\s*:\s*none", attrs, re.I), "Hidden chair count")
    cards = page.split('<div class="jl-wc-col ')[1:]
    require(len(cards) == int(count), "Chair count mismatch")
    rows, skipped, seen = [], {}, set()
    for pos, card in enumerate(cards, 1):
        title = None
        try:
            (link, title), = re.findall(r'<a href="([^"]+)" class="woocommerce-loop-product-link p-url">([^<]+)</a>', card)
            title = clean(title)
            slug, = re.findall(re.escape(BASE) + rf"product/({SLUG})/$", link)
            require(title and "\ufffd" not in title and slug not in seen, "Unverified chair")
            amount, = re.findall(r'<span class="price">(.*?)</div>', card, re.S)
            current, original = prices(amount)
            badge = StockBadge(card).label if "custom-out-of-stock-badge" in card else None
            rows.append(dict(slug=slug, title=title, price_aud=current, original_price_aud=original,
                             stock_label=badge, url=link))
            seen.add(slug)
        except ValueError:
            skipped[pos] = title or "unreadable"
    require(rows or (count == "0" and not re.search(
        r"woocommerce-loop-product-link|jl-wc-col|unavailable|unable to load|maintenance|\ufffd", page, re.I)),
        "No readable chairs")
    return stamp, rows, skipped


def chair(page, row):
    stamp = revision(page, row["url"])
    title, = re.findall(r'<h1 class="product_title [^"]*">([^<]+)</h1>', page)
    require(clean(title) == row["title"], "Chair title changed")
    amount, = re.findall(r'<p class="price">(.*?)</p>', page, re.S)
    values = re.findall(r'property="product:price:amount" content="([^"]+)"', page)
    currency = re.findall(r'property="product:price:currency" content="([^"]+)"', page)
    require(prices(amount) == (row["price_aud"], row["original_price_aud"]) and set(currency) == {"AUD"} and values and
            all(re.fullmatch(r"\d+(?:\.\d{1,2})?", v) and Decimal(v) == Decimal(row["price_aud"]) for v in values),
            "Conflicting chair prices")
    ids = re.findall(r'<span class="sku">([^<]+)</span>', page)
    sku = clean(ids[0]) if len(ids) == 1 and "\ufffd" not in ids[0] else None
    blocks = re.findall(r'<span class="eh-accordion-title">Dimensions</span>\s*<span[^>]*>[^<]*</span>\s*'
                        r'</button>\s*<div class="eh-accordion-content"[^>]*>(.*?)</div>', page, re.S)
    dimensions = []
    if len(blocks) == 1 and "\ufffd" not in blocks[0]:
        dimensions = [clean(p) for p in re.findall(r"<p>(.*?)</p>", blocks[0], re.S) if clean(p)]
        if " ".join(dimensions) != clean(blocks[0]):
            dimensions = []
    return stamp, dict(row, sku=sku or None, dimensions=dimensions or None)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("series", type=plain, choices=RANGES)
    parser.add_argument("slug", nargs="?", help="Exact chair slug from this range")
    parser.add_argument("--json", action="store_true")
    url = BASE
    try:
        args = parser.parse_args(argv)
        slug = plain(args.slug)
        if args.slug is not None and not re.fullmatch(SLUG, slug):
            raise Invalid("Use the chair slug shown in the listing")
        url = BASE + RANGES[args.series] + "/"
        stamp, rows, skipped = listing(fetch(url), url)
        total = len(rows) + len(skipped)
        details = {}
        missing = []
        if slug and total:
            matches = [r for r in rows if r["slug"] == slug]
            if not matches:
                if skipped:
                    raise ValueError("No verifiable chair match in partial range")
                raise Invalid("No matching chair in this range")
            row, = matches
            details.update(range_url=url, range_modified=stamp)
            url = row["url"]
            stamp, item = chair(fetch(url), row)
            missing = [k for k in ("sku", "dimensions") if not item[k]]
            rows = [item]
        meta = provenance(url, "Ergohuman Australia", latest_data=stamp, licence="© Ergohuman Australia")
        meta.update(**details, currency="AUD", note=NOTE, total=total, returned=len(rows), paging_complete=True,
                    partial=bool(skipped or missing), skipped_count=len(skipped), skipped_positions=list(skipped),
                    skipped_names=list(skipped.values()), missing=missing)
        if not total:
            meta["note"] += " No chairs listed. Availability unknown."
        return result_envelope(rows, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              provenance(url, "Ergohuman Australia"), retry_after=exc.retry_after)
    except ValueError as exc:
        code, message = 6, f"Cannot verify chair data: {exc}"
    return error_envelope(code, message, provenance(url, "Ergohuman Australia"))


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(m["source_url"], doc["error"]["message"], file=sys.stderr)
    else:
        print(m["source_url"], "Modified", m["latest_data"], "Retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "chairs on one page.", m["note"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], "unknown fields", m["missing"])
            for position, name in zip(m["skipped_positions"], m["skipped_names"]):
                print(position, name)
        for r in doc["results"]:
            previous = "was AUD " + r["original_price_aud"] if r["original_price_aud"] else ""
            print(r["slug"], "|", r["title"], "| AUD", r["price_aud"], previous, r["stock_label"] or "", r["url"])
            if "sku" in r:
                print("SKU", r["sku"] or "unknown")
                print(" | ".join(r["dimensions"] or ["Dimensions unknown"]))
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
