#!/usr/bin/env python3
"""Find listed online rates and priced weight options for Australian bulk foods."""
import unicodedata
import argparse
from collections import Counter
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import unstruck_prices, visible_html

OWNER = "The Source Bulk Foods"
# HTML rel is a space-separated list of case-insensitive tokens.
NEXT_LINK = re.compile(r"""\srel\s*=\s*(?:["'](?:[^"']*\s)?next(?=[\s"'])|next(?=[\s/>]))""", re.I)
HOST = "shop.thesourcebulkfoods.com.au"
ROOT = f"https://{HOST}/"
RIGHTS = "© The Source Bulk Foods. All rights reserved."
CATEGORIES = {"rice": "Rice", "grains": "Grains", "beans-pulses": "Beans & Pulses",
              "nuts": "Nuts", "seeds": "Seeds", "flour": "Flour & Baking", "pasta": "Pasta",
              "dried-fruit": "Dried Fruit"}
NOTE = ("Online AUD including GST. No location selected or effective date shown. "
        "Local stock, in-store prices and shipping unknown.")


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def same_page(url, other):
    requested, actual = urlsplit(url), urlsplit(other)
    return (actual.scheme == "https" and actual.hostname == HOST and actual.port in (None, 443)
            and actual.path.removesuffix("/") == requested.path.removesuffix("/")
            and not actual.query)


def canonical_matches(page, url):
    links = re.findall(r'<link rel="canonical" href="([^"]+)"', page)
    return len(links) == 1 and same_page(url, links[0])


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    if not same_page(url, final):
        raise ValueError("Redirect changed the requested page or parameters")
    return body.decode("utf-8", "replace")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def category_name(value):
    name = plain(value)
    for slug, label in CATEGORIES.items():
        if name in (plain(slug), plain(label), plain(label.replace("&", "and"))):
            return slug
    return name


def text(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", markup)).split())


def one_detail(pattern, card):
    matches = re.findall(pattern, card, re.S)
    if len(matches) != 1:
        raise ValueError("Missing or ambiguous product details")
    return matches[0]


def product(card):
    if "\ufffd" in card:
        raise ValueError("Unreadable product card")
    title = one_detail(r'<h2 class="woocommerce-loop-product__title">(.*?)</h2>', card)
    url = one_detail(r"<a href='([^']+)' class='more_info'>More Info</a>", card)
    if not text(title) or not re.fullmatch(re.escape(ROOT) + r"product/[a-z0-9-]+/", url):
        raise ValueError("Missing product or unexpected product link")
    for anchor in re.findall(r"<a\b[^>]*>", card, re.I):
        if "woocommerce-loop-product__link" in anchor:
            target = one_detail(r"""\shref=["']([^"']+)["']""", anchor)
            if target != url:
                raise ValueError("Product title and details link disagree")
    label = one_detail(r'<span class="price">(.*?)</a>', card)
    rate = re.fullmatch(r"\$(\d+\.\d\d)(/100g)?", text(unstruck_prices(label, amount_context=True)))
    if not rate or "instock" not in card.split('"', 1)[0].split():
        raise ValueError(f"Unknown price or listing state for {text(title)}")
    prices = []
    if rate[2]:
        control, selector = one_detail(r'Weight\s*(<select [^>]*name="quantity"[^>]*>)(.*?)</select>', card)
        options = re.findall(r"(<option\b[^>]*>)(.*?)</option>", selector, re.S)
        if (len(options) < 2 or text(options[0][1]) != "Select Amount"
                or len(options) != card.count("<option") or re.search(r"\bdisabled\b", control + selector, re.I)
                or re.search(r"\bhidden\b", control + "".join(tag for tag, _ in options[1:]), re.I)):
            raise ValueError("Missing or unavailable weight options")
        for _, entry in options[1:]:
            option = re.fullmatch(r"(\d+(?:\.\d+)?\s*(?:kg|g))\s*\(\$(\d+\.\d\d)\)",
                                  text(unstruck_prices(entry, amount_context=True)))
            if not option or any(item["weight"] == option[1] for item in prices):
                raise ValueError(f"Changed weight option for {text(title)}")
            prices.append(dict(weight=option[1], price_aud=option[2]))
    elif "<select" in card or "Qty" not in card:
        raise ValueError("Unrecognised pack format")
    return dict(product=text(title), product_url=url, price_aud=rate[1],
                per="100g" if rate[2] else "item", weight_options=prices)


def parse(page, url, category):
    page = visible_html(page, prices=True, retain_hidden=r'<option\b')
    page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.S | re.I)
    if (not canonical_matches(page, url) or "</html>" not in page
            or "location is currently not selected" not in page
            or NEXT_LINK.search(page) or 'class="woocommerce-pagination"' in page
            or re.search(r'class="[^"]*\bpage-numbers\b', page)):
        raise ValueError("Unexpected category, paging or location selection")
    title, = re.findall(r"<h1>(.*?)</h1>", page, re.S)
    listing, = re.findall(r'<ul class="products [^"]*">(.*?)</ul>', page, re.S)
    outside = page.replace(listing, "")
    cards = re.findall(r'<li\b.*?</li>', listing, re.S)
    if (text(title) != CATEGORIES[category] or not cards or listing.count("<li") != len(cards)
            or listing.count("</li>") != len(cards)
            or re.sub(r'<li\b.*?</li>', '', listing, flags=re.S).strip()
            or "\ufffd" in outside or 'class="woocommerce-loop-product__title"' in outside):
        raise ValueError("Incomplete or changed category listing")
    prefix = '<li class="product type-product '
    links = Counter(re.findall(r"<a href='([^']+)' class='more_info'>More Info</a>", listing))
    rows, skipped = [], []
    for pos, card in enumerate(cards, 1):
        try:
            if not card.startswith(prefix):
                raise ValueError("Unknown product card")
            row = product(card[len(prefix):])
            if links[row["product_url"]] > 1:
                raise ValueError("Duplicate product link")
            rows.append(row)
        except ValueError as exc:
            heading = re.search(r"<h2\b[^>]*>(.*?)</h2>", card, re.S)
            name = text(heading[1]) if heading else ""
            skipped.append(dict(position=pos, product=name or f"Card {pos}", reason=str(exc)))
    return rows, skipped


def request(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("category", type=category_name, choices=CATEGORIES)
    parser.add_argument("match", nargs="?", help="Words in the product title")
    parser.add_argument("--json", action="store_true")
    url = ROOT + "shop/"
    try:
        args = parser.parse_args(argv)
        words = plain(args.match).split()
        if args.match is not None and not words:
            raise Invalid("Enter nonempty search words")
        url = ROOT + f"product-category/{args.category}/"
        page = fetch_text(url, allowed_hosts=[HOST], timeout=15, max_bytes=1_000_000)
        rows, skipped = parse(page, url, args.category)
        matches = [r for r in rows if all(w in plain(r["product"]) for w in words)]
        meta = provenance(url, OWNER, licence=RIGHTS)
        meta.update(category=CATEGORIES[args.category], total=len(rows) + len(skipped), returned=len(matches),
                    skipped=skipped, skipped_count=len(skipped), partial=bool(skipped),
                    paging_complete=True, note=NOTE)
        if not matches:
            if skipped:
                return error_envelope(6, "Cannot verify a match. Some product cards were unreadable.", meta)
            return error_envelope(2, "No matching title in that category. Availability unknown.", meta)
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER, licence=RIGHTS))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc),
                              provenance(url, OWNER, licence=RIGHTS), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Could not verify price listing: {exc}", provenance(url, OWNER, licence=RIGHTS))


def main(argv):
    data = request(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, m["source_url"], "retrieved", m["retrieved_at"], RIGHTS)
        print(m["returned"], "of", m["total"], m["category"], m["note"])
        for row in data["results"]:
            print(row["product"], "AUD", row["price_aud"], "per", row["per"], row["product_url"])
            for entry in row["weight_options"]:
                print(" ", entry["weight"], "AUD", entry["price_aud"])
    if "--json" not in argv and m.get("partial"):
        stream = sys.stderr if "error" in data else sys.stdout
        print("Skipped", m["skipped_count"], "product cards", file=stream)
        for item in m["skipped"]:
            print("  {position} | {product} | {reason}".format(**item), file=stream)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
