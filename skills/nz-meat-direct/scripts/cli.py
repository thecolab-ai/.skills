#!/usr/bin/env python3
"""Find Meat Direct NZ product links or read a single page of GST-inclusive prices."""
import unicodedata
import argparse
from collections import Counter
from datetime import datetime, timezone
import xml.etree.ElementTree as ET
import json
from pathlib import Path
import re
import sys
import html
from decimal import Decimal, InvalidOperation

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "meatdirect.co.nz"
BASE = "https://" + HOST
INDEX = BASE + "/product-sitemap.xml"
OWNER = "Meat Direct Limited"
MIN_PRODUCTS = 100
NOTE = ("NZD including GST, excluding delivery. Listed amounts only. Weight basis may be unknown. "
        "Some ham and salmon prices require weighing. Stock and order acceptance unknown. "
        "Page dates can be old and are not price dates.")
FETCH = dict(allowed_hosts={HOST}, timeout=15, max_bytes=1_000_000)


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def fetch_text(url, **options):
    raw, _, final = nzfetch.fetch_bytes(url, expect_json=False, **options)
    if final.removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Unexpected destination for requested page")
    return raw.decode("utf-8")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def timestamp(raw):
    stamp = datetime.fromisoformat(raw)
    if not stamp.tzinfo or stamp > datetime.now(timezone.utc):
        raise ValueError("Invalid page timestamp")
    return stamp.astimezone(timezone.utc).isoformat()


def catalog(xml):
    if "<!DOCTYPE" in xml or "<!ENTITY" in xml or "\ufffd" in xml:
        raise ValueError("Unexpected sitemap encoding or declaration")
    root = ET.fromstring(xml)
    if not root.tag.endswith("/sitemap/0.9}urlset"):
        raise ValueError("Unexpected product index")
    items, skipped = {}, []
    shops = 0
    for number, node in enumerate(root, 1):
        if not node.tag.endswith("}url"):
            raise ValueError("Unexpected product index layout")
        # Product images have their own nested loc fields.
        url = node.findtext("{*}loc") or ""
        if url == BASE + "/shop/":
            if len(node.findall("{*}loc")) != 1:
                raise ValueError("Ambiguous shop URL")
            modified, = node.findall("{*}lastmod")
            timestamp(modified.text or "")
            shops += 1
            continue
        match = re.fullmatch(re.escape(BASE) + "/product/([a-z0-9-]+)/", url)
        try:
            if not match or match[1] in items or len(node.findall("{*}loc")) != 1:
                raise ValueError
            modified, = node.findall("{*}lastmod")
            items[match[1]] = dict(slug=match[1], url=url, page_modified=timestamp(modified.text or ""))
        except ValueError:
            name = match[1] if match else "unidentified"
            skipped.append(f"{name} (index row {number})")
    if shops != 1 or not items or len(root) - shops < MIN_PRODUCTS:
        raise ValueError("Missing or short product index")
    return items, skipped


def matches(slug, terms):
    # Decimal points are hyphens in URLs. Keep the two digits together.
    name = plain(slug)
    return all(re.sub(r"(?<=\d)\.(?=\d)", " ", term) in name for term in terms)


def amount(value):
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", str(value)):
        raise ValueError("Invalid option price")
    price = Decimal(str(value))
    cents = price.quantize(Decimal("0.01"))
    # WooCommerce serialises some decimal prices as long binary float expansions.
    if cents <= 0 or abs(price - cents) > Decimal("0.00000001"):
        raise ValueError("Unexpected fraction of a cent")
    return str(cents)


def options(page, low, high, skipped):
    attrs = {}
    for key, body in re.findall(r'<select\b[^>]* name="attribute_([a-z0-9_-]+)"[^>]*>(.*?)</select>', page, re.S):
        label, = re.findall(r'<label for="' + key + r'">(.*?)</label>', page, re.S)
        choices = [(html.unescape(v), clean(x)) for v, x in re.findall(
            r'<option value="([^"]+)"[^>]*>(.*?)</option>', body, re.S)]
        if (not choices or not clean(label)
                or len(dict(choices)) != len(choices) or key in attrs):
            raise ValueError("Invalid option list")
        attrs[key] = (clean(label), dict(choices))

    blocks = re.findall(r'data-product_variations="([^"]+)"', page)
    if not blocks and not attrs and "variations_form" not in page and low == high:
        return [dict(options={}, price_nzd=low)]
    block, = blocks
    variants = json.loads(html.unescape(block), parse_float=Decimal)
    if not attrs or not isinstance(variants, list) or not variants:
        raise ValueError("Missing product options")
    candidates = []
    skipped_before = len(skipped)
    for number, variant in enumerate(variants, 1):
        selected = {}
        try:
            selected = {label: choices[variant["attributes"]["attribute_" + key]]
                        for key, (label, choices) in attrs.items()}
            if (variant["variation_is_visible"] is not True or not all(selected.values())
                    or len(variant["attributes"]) != len(attrs) or len(selected) != len(attrs)):
                raise ValueError
            price = amount(variant["display_price"])
            if not Decimal(low) <= Decimal(price) <= Decimal(high):
                raise ValueError
            candidates.append((number, selected, price))
        except (ValueError, KeyError, TypeError, InvalidOperation):
            name = ", ".join(selected.values()) or "unidentified"
            skipped.append(f"{name} (option {number})")
    # Labels follow the fixed select order. Never choose between duplicate selections by position.
    counts = Counter(tuple(selected.values()) for _, selected, _ in candidates)
    rows = []
    for number, selected, price in candidates:
        if counts[tuple(selected.values())] > 1:
            skipped.append(f"{', '.join(selected.values())} (option {number})")
        else:
            rows.append(dict(options=selected, price_nzd=price))
    if not rows:
        raise ValueError("No verifiable option prices")
    missing = len(skipped) - skipped_before
    for label, choices in attrs.values():
        if len(set(choices.values()) - {row["options"][label] for row in rows}) > missing:
            raise ValueError("Incomplete option prices")
    prices = [Decimal(r["price_nzd"]) for r in rows]
    if not missing and (min(prices), max(prices)) != (Decimal(low), Decimal(high)):
        raise ValueError("Option prices disagree with visible price")
    return rows


def pack_notes(page):
    # Keep the shop's words about weights and pricing, plus any attached pack list.
    section = re.search(r'<div\b[^>]* id="tab-description"[^>]*>(.*?)</div>', page, re.S)
    notes = []
    if section:
        for paragraph, contents in re.findall(
                r"<p\b[^>]*>(.*?)</p>(?:\s*<ul\b[^>]*>(.*?)</ul>)?", section[1], re.S):
            sentences = re.split(r"(?<=[.!?])\s+", clean(paragraph))
            relevant = [s for s in sentences if re.search(
                r"\d\s*(?:kg|g)\b|\b(?:price|priced|per pack|weighed|pets?|(?:extra|additional) payment)\b",
                s, re.I)]
            if relevant:
                notes.extend(relevant)
                notes.extend(clean(x) for x in re.findall(r"<li\b[^>]*>(.*?)</li>", contents, re.S))
    return notes


def product(page, item, skipped):
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.I | re.S)
    if "</html>" not in page or "\ufffd" in page or re.search(r"""\brel\s*=\s*['"]?next\b""", page, re.I):
        raise ValueError("Incomplete or paginated product")
    modified, = re.findall(r'<meta property="article:modified_time" content="([^"]+)"', page)
    canonical, = re.findall(r'<link rel="canonical" href="([^"]+)"', page)
    if canonical != item["url"] or timestamp(modified) != item["page_modified"]:
        raise ValueError("Page date and index disagree")
    header, = re.findall(r"<header\b[^>]*>(.*?)</header>", page, re.S)
    banner, navigation = re.findall(r"<section\b[^>]*>(.*?)</section>", header, re.S)
    if "Ordering and Deliveries" not in clean(navigation) or not clean(banner):
        raise ValueError("Missing shop notice or changed header")
    title, = re.findall(r'<h1\b[^>]*class="brxe-product-title"[^>]*>(.*?)</h1>', page, re.S)
    price, = re.findall(r'<p class="price">(.*?)</p>', page, re.S)
    dollars = r"\$ *([0-9]+\.[0-9]{2})"
    label = clean(price)
    plain = re.fullmatch(dollars + r" incl GST", label)
    sale = re.fullmatch(dollars + r" Original price was: \$\1\. " + dollars + r" Current price is: \$\2\. incl GST", label)
    span = re.fullmatch(dollars + " – " + dollars + r" Price range: \$\1 through \$\2 incl GST", label)
    if not clean(title) or not (plain or sale or span):
        raise ValueError("Unrecognised price or title")
    low = amount(plain[1] if plain else sale[2] if sale else span[1])
    if sale and Decimal(amount(sale[1])) <= Decimal(low):
        raise ValueError("Sale price contradicts original price")
    if re.search(r"<(?:s|del|strike)\b|line-through", price.split("Original price was:")[-1], re.I):
        raise ValueError("Withdrawn price")
    rows = options(page, low, amount(span[2]) if span else low, skipped)
    stock = re.findall(r'<p class="stock out-of-stock">(.*?)</p>', page, re.S)
    return rows, dict(title=clean(title), shop_notice=clean(banner), page_modified=item["page_modified"],
                      pack_notes=pack_notes(page), original_price_nzd=amount(sale[1]) if sale else None,
                      currency="NZD", warning=NOTE, listed_out_of_stock=clean(stock[0]) if stock else None)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("command", choices=["find", "price"])
    parser.add_argument("query", help="URL words for find, exact product slug for price")
    parser.add_argument("--json", action="store_true")
    url = INDEX
    skipped = []
    try:
        args = parser.parse_args(argv)
        terms = plain(args.query).split()
        if not any(terms):
            raise InputError("Provide product URL words or a slug")
        items, skipped = catalog(fetch_text(INDEX, **FETCH))
        if args.command == "find":
            rows = [v for k, v in items.items() if matches(k, terms)]
            if not rows and skipped:
                raise ValueError("Cannot verify a match with incomplete product links")
            if not rows:
                raise InputError("No matching URL name in product index")
            info = dict(warning="URL matches only. Slugs may be outdated. Use price to read the actual product.")
        else:
            slug = args.query if args.query in items else "-".join(terms)
            if slug not in items and skipped:
                raise ValueError("Cannot verify a slug with incomplete product links")
            if slug not in items:
                raise InputError("Unknown product slug. Use find first.")
            item = items[slug]
            url = item["url"]
            rows, info = product(fetch_text(url, **FETCH), item, skipped)
        meta = provenance(url, OWNER, latest_data=None)
        meta.update(info, index_url=INDEX, indexed_products=len(items), total=len(rows), paging_complete=True,
                    skipped_count=len(skipped), skipped=skipped)
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, ET.ParseError, InvalidOperation) as exc:
        meta = provenance(url, OWNER)
        meta.update(skipped=skipped, skipped_count=len(skipped))
        return error_envelope(6, f"Cannot verify Meat Direct listing: {exc}", meta)


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(OWNER, meta["indexed_products"], "indexed products.", meta["warning"])
        if "title" in meta:
            print(meta["shop_notice"])
            print(meta["title"], "page modified", meta["page_modified"], meta["listed_out_of_stock"] or "")
            if meta["original_price_nzd"]:
                print("Original price NZD", meta["original_price_nzd"])
            for note in meta["pack_notes"]:
                print(" ", note)
            print(meta["total"], "listed price options")
            for row in data["results"]:
                print("NZD", row["price_nzd"], *(f"{k}: {v}" for k, v in row["options"].items()))
        else:
            print(meta["total"], "URL matches")
            for row in data["results"]:
                print(row["slug"], row["url"], "modified", row["page_modified"])
        print(meta["source_url"], "retrieved", meta["retrieved_at"])
    if "--json" not in argv and data["meta"].get("skipped"):
        print("Skipped", data["meta"]["skipped_count"], "rows:", ", ".join(data["meta"]["skipped"]), file=sys.stderr)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
