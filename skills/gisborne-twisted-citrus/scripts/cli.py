#!/usr/bin/env python3
"""Canonical Python CLI for gisborne-twisted-citrus."""
from __future__ import annotations

import html
from collections import Counter
import unicodedata
import argparse
from datetime import date, datetime
import math
import re
from html import unescape
from pathlib import Path
from html.parser import HTMLParser
import json
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from nztime import NZ
import nzfetch  # noqa: E402

SOURCE_URL = "https://twistedcitrus.co.nz/whats-in-season"
PUBLISHER = "Twisted Citrus"
LICENCE = "Copyright Twisted Citrus. All rights reserved."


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


WARNING = ("Undated season guide. Labels may be stale. Available Now can include pre-orders. "
           "Stock and delivery dates are unconfirmed.")


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"twistedcitrus.co.nz"}, timeout=12, max_bytes=2_500_000,
                                        expect_json=False)
    if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirect changed the season guide or product")
    return body.decode("utf-8")


def clean_markup(markup):
    return " ".join(unescape(re.sub("<[^>]+>", " ", markup)).split())


# Restrict plural handling to produce, leaving cultivar names like Hass intact.
SINGULAR = {fruit + "s": fruit for fruit in (
    "apple", "avocado", "banana", "feijoa", "grape", "grapefruit", "lemon", "lime",
    "mandarin", "nectarine", "orange", "pear", "persimmon", "plum", "tangelo", "tamarillo",
)}
SINGULAR.update(peaches="peach", cherries="cherry", blueberries="blueberry", leaves="leaf")


def matches_name(query, name):
    """Keep fragment matches and allow whole words in cultivar-first order."""
    query, name = plain(query), plain(name)
    if query in name:
        return True
    words = {SINGULAR.get(w, w) for w in name.split()}
    return all(SINGULAR.get(w, w) in words for w in query.split())


def catalogue(page, skipped):
    marker = '<section class="wrapper cat-main cat-main--flex in-season">'
    board, end, _ = page.partition(marker)[2].partition("</section>")
    if (page.count(marker) != 1 or not end or "</html>" not in page or "Fruit In Season</h1>" not in page
            or re.search(r"pagination|load more|next page", page, re.I)
            or re.search(r"""\srel\s*=\s*(?:["']\s*(?:[\w.-]+\s+)*)?next(?=[\s"'>])""", page, re.I)):
        raise ValueError("incomplete or paginated season guide")
    header, *cards = board.split('<div class="product-box">')
    if not cards or header.strip() or board.count("product-box") != len(cards):
        raise ValueError("missing or unrecognised seasonal fruit cards")
    rows = []
    # Do not let a duplicated slug pick an arbitrary product for a price lookup.
    links_by_card = [re.findall('href="([^"]+)"', card) for card in cards]
    paths = Counter(links[0] for links in links_by_card if len(links) == 2 and links[0] == links[1])
    for i, (card, links) in enumerate(zip(cards, links_by_card), 1):
        if card.count("<article>") > 1:
            raise ValueError("Ambiguous seasonal card boundaries")
        labels = re.findall('<span class="(?:outline|full)">([^<]+)</span>', card)
        names = re.findall("<h2>([^<]+)</h2>", card)
        buttons = re.findall('<a class="button(?: green)?" href="(/product/[A-Za-z0-9-]+)">(Remind me|Order now)</a>', card)
        name = clean_markup(names[0]) if len(names) == 1 else ""
        label = clean_markup(labels[0]) if len(labels) == 1 else ""
        identity = name or (links[0] if links else "unnamed")
        if (not name or not label or len(buttons) != 1 or links != [buttons[0][0]] * 2
                or not card.strip().endswith("</div>") or card.count("</div>") != card.count("<div") + 1
                or any(card.count(tag) != 1 for tag in ("<article>", "<h2>", "</article>",
                                                       'class="tags"', 'class="button-group"'))):
            skipped.append(f"card {i} {identity} (incomplete)")
            continue
        path, button = buttons[0]
        if paths[path] != 1 or (button == "Order now") != (label == "Available Now"):
            skipped.append(f"card {i} {identity} (duplicate or conflicting listing)")
            continue
        rows.append({"name": name, "season_label": label, "button": button, "slug": path.split("/")[-1],
                     "product_url": "https://twistedcitrus.co.nz" + path})
    if not rows:
        raise ValueError("No verifiable seasonal fruit cards")
    return rows


class Sizes(HTMLParser):
    """The button attributes themselves contain HTML for instalment logos."""

    def __init__(self):
        super().__init__()
        self.options = []
        self.skipped = []
        self.sizes = Counter()
        self.price_attributes = 0
        self.open_option = None

    def handle_starttag(self, tag, attrs):
        if tag != "button":
            return
        if self.open_option is not None or len(dict(attrs)) != len(attrs):
            raise ValueError("ambiguous size option")
        self.open_option = dict(attrs), []

    def handle_data(self, data):
        if self.open_option is not None:
            self.open_option[1].append(data)

    def handle_endtag(self, tag):
        if tag != "button":
            return
        if self.open_option is None:
            raise ValueError("missing size option")
        attrs, text = self.open_option
        self.open_option = None
        size = " ".join("".join(text).split())
        # Count even damaged buttons so a duplicate cannot validate the default.
        self.sizes[size] += 1
        self.price_attributes += "data-price" in attrs
        amount = attrs.get("data-price") or ""
        selected = "box-selected" in (attrs.get("class") or "").split()
        if (not size or not re.fullmatch(r"\d+\.\d\d", amount) or not 0 < float(amount) < math.inf
                or attrs.get("data-salep") != "0.00" or "disabled" in attrs or "hidden" in attrs
                or attrs.get("data-byo") != "0"):
            if selected:
                raise ValueError("missing, discounted or unsupported default option")
            position = len(self.options) + len(self.skipped) + 1
            self.skipped.append(f"pack {position} {size} (missing, discounted or unsupported option)")
            return
        self.options.append({"pack": size, "price_nzd": float(amount), "selected": selected})


def prices(page, row, skipped):
    body = re.sub(r"<script\b[^>]*>.*?</script>", "", page, flags=re.S | re.I)
    product = re.findall(r'<script type="application/ld\+json">\s*(\{.*?\})\s*</script>', page, re.S)
    products = [obj for raw in product if isinstance(obj := json.loads(raw), dict) and obj.get("@type") == "Product"]
    title = re.findall(r"<h1>([^<]+)</h1>", body)
    offer = products[0].get("offers") if len(products) == 1 else None
    name = products[0].get("name") if len(products) == 1 else None
    if (not isinstance(offer, dict) or offer.get("url") != row["product_url"] or "</html>" not in body
            or len(title) != 1 or not isinstance(name, str) or not name.strip()
            or clean_markup(title[0]) != " ".join(name.split()) or offer.get("priceCurrency") != "NZD"):
        raise ValueError("product identity or currency changed")
    prefix, _, pricing = body.partition('<div class="pricing-container">')
    options, end, _ = pricing.partition('<div class="payment-item flex-row">')
    notices = re.findall('<p class="pre-order-message">(.*?)</p>', prefix, re.S)
    if (not end or "Choose your size" not in options or len(notices) > 1
            or body.count("pre-order-message") != len(notices) or (notices and not clean_markup(notices[0]))
            or (not notices and re.search(r"pre[- ]?order", clean_markup(prefix), re.I))):
        raise ValueError("missing pricing or changed pre-order information")
    parser = Sizes()
    parser.feed(options)
    parser.close()
    skipped.extend(parser.skipped)
    count = len(parser.options) + len(parser.skipped)
    packs = []
    for pack in parser.options:
        if parser.sizes[pack["pack"]] > 1:
            skipped.append(f"pack {pack['pack']} (duplicate size)")
        else:
            packs.append(pack)
    selected = [p for p in packs if p["selected"]]
    shown = re.findall(r'id="price-text">\$(\d+\.\d\d)</p>', pricing)
    if (len(selected) != 1 or parser.open_option is not None
            or count != options.count("<button")
            or parser.price_attributes != len(re.findall(r"\sdata-price\s*=", body, re.I))
            or len(shown) != 1 or float(shown[0]) != selected[0]["price_nzd"] or shown[0] != offer.get("price")):
        raise ValueError("incomplete options or conflicting prices")
    until = offer.get("priceValidUntil")
    if until is not None and not isinstance(until, str):
        raise ValueError("invalid offer date")
    return dict(row, product_name=clean_markup(title[0]), packs=packs,
                pre_order_notice=clean_markup(notices[0]) if notices else None,
                offer_availability=offer.get("availability"), price_valid_until=offer.get("priceValidUntil"))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = ArgumentParser(description="Twisted Citrus season guide and pack prices", allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--name", help="part of variety name")
    mode.add_argument("--available", action="store_true", help="cards labelled Available Now, including pre-orders")
    mode.add_argument("--prices", metavar="SLUG", help="pack prices for one Available Now slug")
    parser.add_argument("--json", action="store_true")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        if args.name is not None and not plain(args.name):
            raise InputError("provide a variety name")
        if args.prices is not None and not re.fullmatch("[A-Za-z0-9-]+", args.prices):
            raise InputError("provide a product slug from the season guide")
        skipped = []
        rows = catalogue(fetch(SOURCE_URL), skipped)
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
        meta.update(total_varieties=len(rows) + len(skipped), skipped=skipped, paging_complete=True, warning=WARNING,
                    time_zone="Pacific/Auckland", guide_updated=None)
        if args.name:
            rows = [r for r in rows if matches_name(args.name, r["name"])]
        if args.available or args.prices:
            rows = [r for r in rows if r["season_label"] == "Available Now"]
        if args.prices:
            rows = [r for r in rows if r["slug"] == args.prices]
            if rows:
                meta.update(product_url=rows[0]["product_url"], currency="NZD", gst="included",
                            basis="Listed pack, excluding delivery and subscriptions")
                rows = [prices(fetch(meta["product_url"]), rows[0], skipped)]
                until = rows[0]["price_valid_until"]
                if until is not None and date.fromisoformat(until) < datetime.now(NZ).date():
                    meta["warning"] += " The published offer has expired. Current pack prices unknown."
                meta["product_retrieved_at"] = provenance(meta["product_url"], PUBLISHER)["retrieved_at"]
        meta.update(partial=bool(skipped), skipped_count=len(skipped))
        if not rows:
            if skipped:
                raise ValueError("No verified match in incomplete guide. Skipped " + ", ".join(skipped))
            raise InputError("no matching season card (prices require an Available Now slug)")
        meta["returned"] = len(rows)
    except (ValueError, nzfetch.FetchError) as exc:
        if isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError):
            code = 6 if str(exc).startswith(("HTTP 404 ", "HTTP 410 ")) else 5
        else:
            code = 2 if isinstance(exc, InputError) else 6
        if "--json" in argv:
            print(json.dumps(error_envelope(code, str(exc), meta, retry_after=getattr(exc, "retry_after", None))))
        else:
            print(f"{exc} ({SOURCE_URL})", file=sys.stderr)
        return code
    if args.json:
        print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
    else:
        print(f"{PUBLISHER} | {len(rows)} of {meta['total_varieties']} varieties | {meta['warning']}")
        if skipped:
            print("Partial. Skipped", len(skipped), *skipped)
        for row in rows:
            print(f"{row['name']} | {row['season_label']} | {row['button']} | {row['slug']} | {row['product_url']}")
            if args.prices:
                print(row["pre_order_notice"] or "Pre-order details unknown")
                print(f"Offer metadata {row['offer_availability']} | Valid until {row['price_valid_until'] or 'unknown'}")
                print(meta["basis"] + ", GST included")
                for pack in row["packs"]:
                    print(f"{pack['pack']} NZD {pack['price_nzd']:.2f}")
                print(f"Product retrieved {meta['product_retrieved_at']}")
        print(f"{SOURCE_URL} retrieved {meta['retrieved_at']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
