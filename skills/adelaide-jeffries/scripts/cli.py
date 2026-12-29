#!/usr/bin/env python3
"""Read Jeffries Adelaide shop prices and product-specific unit labels."""
import argparse
from collections import Counter
from datetime import datetime
import hashlib
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import unstruck_prices, visible_html

HOST = "jeffries.com.au"
SHOP = f"https://{HOST}/home-gardening/shop/"
# Both reviewed graphics read “1 unit = 0.76m³”. Verify each against its own bytes.
UNIT_LABEL = f"https://{HOST}/wp-content/uploads/2015/11/1-Trailer-load-image.jpg"
UNIT_DIGEST = "95f24cee637e5fb56a75630d72fc7e07b6d16d3fece3ea61f2dbb4992ed0a06c"
MULCH_LABEL = f"https://{HOST}/wp-content/uploads/2021/10/Trailer-icon-6x4-1-300x144.png"
MULCH_DIGEST = "e9943855f4721b66a29ae86da829cabf3fb1ddc2618efe9597df43fe1badbac7"
SLUG = r"[a-z0-9]+(?:-[a-z0-9]+)*"
NOTICE = ("AUD including GST under the online store terms. Shipping excluded. "
          "Page modification dates only. Price effective date and stock unknown.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(s):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", s)).split())


def product_words(text):
    return re.sub(r"\band\b", "&", plain(text)).replace("&", " & ").split()


def require(valid, message):
    if not valid:
        raise ValueError(message)


def check_page(page, pattern):
    require("</html>" in page and not re.search(r"""\brel\s*=\s*["']?next\b""", page, re.I),
            "Truncated page or unexpected pagination")
    stamp, = re.findall(pattern, page)
    date = datetime.fromisoformat(stamp)
    require(date.tzinfo and date <= datetime.now(date.tzinfo), "Invalid page revision")
    canonical, = re.findall(r'<link rel="canonical" href="([^"]+)"', page)
    return stamp, canonical


def slug(url):
    require(re.fullmatch(re.escape(SHOP) + rf"(?:{SLUG}/)+", url), "Unexpected product link")
    return url.split("/")[-2]


def listing(page):
    page = visible_html(page, keep_scripts=True, prices=True)
    stamp, url = check_page(page, r'"dateModified":"([^"]+)"')
    require(url == SHOP, "Wrong shop")
    count, = re.findall(r'<p class="woocommerce-result-count"[^>]*>\s*Showing all (\d+) results</p>', page)
    cards = re.findall(r'<li class="product [^"]*">(.*?)</li>', page, re.S)
    require(len(cards) == int(count), "Product count mismatch")
    products, skipped = [], []
    identifiers = Counter()
    for pos, card in enumerate(cards, 1):
        titles = re.findall(r'<h2[^>]*>(.*?)</h2>', card, re.S)
        label = (clean(titles[0]) if titles else "") or f"Product {pos}"
        try:
            link, = re.findall(r'<a href="([^"]+)" class="woocommerce-LoopProduct-link ', card)
            key = slug(link)
            # A second listing still makes the slug ambiguous if its title or price is unreadable.
            identifiers[key] += 1
            name, = re.findall(r'<h2 class="woocommerce-loop-product__title">([^<]+)</h2>', card)
            name = clean(name)
            require(name and "\ufffd" not in name, "Missing title")
            value, = re.findall(r'<span class="price">(.*?)</a>', card, re.S)
            price = re.fullmatch(r"\$ (\d+\.\d\d)", clean(unstruck_prices(value, amount_context=True)))
            require(price, "Ambiguous price")
        except ValueError as exc:
            skipped.append(dict(position=pos, name=label, reason=str(exc)))
            continue
        row = dict(slug=key, name=name, price_aud=price[1], url=link)
        products.append((pos, row))
    rows = []
    for pos, row in products:
        if identifiers[row["slug"]] == 1:
            rows.append(row)
        else:
            skipped.append(dict(position=pos, name=row["name"], reason="Ambiguous product identifier"))
    return stamp, rows, sorted(skipped, key=lambda item: item["position"])


def verified_label(page):
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.S | re.I)
    descriptions = re.findall(r'<div class="[^"]*woo--product_short_description">(.*?)</div>', page, re.S)
    if len(descriptions) != 1 or len(re.findall(r"<img\b", descriptions[0], re.I)) != 1:
        return None
    images = re.findall(r'<img\b[^>]*\ssrc="([^"]+)"', descriptions[0])
    digests = {UNIT_LABEL: UNIT_DIGEST, MULCH_LABEL: MULCH_DIGEST}
    if len(images) != 1 or images[0] not in digests:
        return None
    url = images[0]
    try:
        raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15,
                                           max_bytes=200_000, expect_json=False)
    except nzfetch.FetchError:
        return None
    return url if final == url and hashlib.sha256(raw).hexdigest() == digests[url] else None


def detail(page, row):
    stamp, url = check_page(page, r'property="article:modified_time" content="([^"]+)"')
    title, = re.findall(r"<h1>([^<]+)</h1>", page)
    require(slug(url) == row["slug"] and clean(title) == row["name"], "Different product returned")
    value, = re.findall(r'<p class="price"[^>]*>(.*?)</p>', page, re.S)
    price = re.fullmatch(r"\$ (\d+\.\d\d) (per unit|each)", clean(value))
    require(price and price[1] == row["price_aud"], "Check product and shop prices, units or discounts")
    sheets = [{"label": label, "url": href} for href, label in re.findall(
        r'href="(https://jeffries\.com\.au/wp-content/uploads/[\w./-]+\.pdf)"[^>]*>View ((?:Product|Safety) Data Sheet)</a>', page)]
    text = clean(re.sub(r"<(?:script|style)\b.*?</(?:script|style)>", "", page, flags=re.S))
    definitions = set(re.findall(r"1 unit on our online store is equivalent to one [^()]{1,60}"
                                 r"\(([^()]{1,30}) for this product\)", text, re.I))
    definitions.update(re.findall(r"\b1 UNIT = ([^*<]{1,30})\*\*", text))
    # Some pages also list alternative sizes "depending on the product".
    specific = re.sub(r"1 unit on our online store is equivalent to one [^()]{1,90}"
                      r"\(depending on the product\)", "", text, flags=re.I)
    if (price[2] == "per unit" and not definitions
            and not re.search(r"\b(?:1|one|each) unit\b|for this product\)|sold by the|"
                              r"\d\s*(?:tonnes?|kg|m³|m3|litres?)\s*(?:per\s+|/)\s*unit\b", specific, re.I)
            and (label_url := verified_label(page))):
        return stamp, dict(row, canonical=url, basis=price[2], quantity_per_unit="0.76m³",
                           unit_image_url=label_url, sheets=sheets)
    unit = definitions.pop() if len(definitions) == 1 and price[2] == "per unit" else None
    if unit and not re.fullmatch(r"(?:\d+(?:\.\d+)?|\d+/[1-9]\d*)\s*(?:tonnes?|kg|m³|m3|litres?)", unit, re.I):
        unit = None
    return stamp, dict(row, canonical=url, basis=price[2], quantity_per_unit=unit, sheets=sheets)


def fetch(url):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=1_000_000, expect_json=False)
    if final != url and (url, final) != (SHOP + "jeffries/jeffries-organic-compost/",
                                        SHOP + "compost/jeffries-organic-compost/"):
        raise ValueError(f"Unexpected redirect from {url}")
    return raw.decode("utf-8", "replace")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--search", help="words in the listed product name")
    mode.add_argument("slug", nargs="?", help="Exact product slug from the shop listing")
    parser.add_argument("--json", action="store_true")
    meta = provenance(SHOP, "Jeffries Group", licence="© Jeffries. No open licence identified.")
    try:
        args = parser.parse_args(argv)
        if args.slug is not None and not re.fullmatch(SLUG, args.slug):
            raise Invalid("Use the product slug printed by the shop listing")
        words = product_words(args.search)
        if args.search is not None and not words:
            raise Invalid("Supply product name keywords")
        stamp, rows, skipped = listing(fetch(SHOP))
        total = len(rows) + len(skipped)
        meta.update(total=total, skipped=skipped, skipped_positions=[item["position"] for item in skipped],
                    skipped_count=len(skipped), partial=bool(skipped))
        require(rows, "No readable products")
        if words:
            rows = [r for r in rows if all(w in " ".join(product_words(r["name"])) for w in words)]
            if not rows:
                if skipped:
                    raise ValueError("No verifiable match in incomplete shop")
                raise Invalid("No matching product name in shop listing")
        note = NOTICE
        unknown = False
        if args.slug:
            matches = [r for r in rows if r["slug"] == args.slug]
            if not matches:
                if skipped:
                    raise ValueError("No verifiable match in incomplete shop")
                raise Invalid("Unknown product slug. Omit it to list the shop.")
            row, = matches
            meta.update(shop_url=SHOP, shop_modified=stamp, source_url=row["url"])
            stamp, product = detail(fetch(row["url"]), row)
            rows = [product]
            if product["basis"] == "per unit" and not product["quantity_per_unit"]:
                unknown = True
                note += " Product-specific quantity unknown. Do not assume a weight or volume."
        else:
            note += " Listing prices only. Look up a product slug before quoting any unit."
        meta.update(latest_data=stamp, currency="AUD", returned=len(rows), paging_finished=True,
                    partial=bool(skipped) or unknown, note=note)
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify Jeffries shop: {exc}", meta)


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" not in argv and m.get("skipped"):
        print("Skipped", m["skipped_count"], m["skipped"], file=sys.stderr)
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(m["source_url"], doc["error"]["message"], file=sys.stderr)
    else:
        print(m["source_url"], "Modified", m["latest_data"], "Retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "products on one page.", m["note"])
        for row in doc["results"]:
            print(row["slug"], row["name"], "AUD", row["price_aud"], row.get("basis", ""), row["url"])
            if row.get("quantity_per_unit"):
                print("One unit", row["quantity_per_unit"])
            if row.get("unit_image_url"):
                print("Published unit label", row["unit_image_url"])
            for sheet in row.get("sheets", []):
                print(sheet["label"], sheet["url"])
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
