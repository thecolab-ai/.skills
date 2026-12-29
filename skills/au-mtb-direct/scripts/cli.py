#!/usr/bin/env python3
"""Find MTB Direct Australia products and read their published offers."""
import argparse
from collections import Counter
from decimal import Decimal
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qsl, urlencode, urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from source_markup import visible_html

HOST = "www.mtbdirect.com.au"
ROOT = f"https://{HOST}/"
PRODUCT = ROOT + "products/"
TERMS = "MTB Direct website terms. General information only. No open licence identified."
WARNING = ("Undated listing. Online availability may change and does not confirm warehouse stock, "
           "delivery, compatibility or checkout price.")
LIMIT = 10


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def unique_fields(pairs):
    # A second field can silently replace a populated result with an empty one.
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return fields


def request_key(url):
    parts = urlsplit(url)
    query = sorted(parse_qsl(parts.query, keep_blank_values=True, errors="strict"))
    return parts.scheme, parts.netloc, parts.path.removesuffix("/"), query


def text(value):
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError("Missing or unreadable text")
    return value.strip()


def handle(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,254}", value):
        raise ValueError("Expected a product handle")
    return value


def search_text(value):
    # Keep model-number hyphens. The store tokenises RD-M6000 and RD M6000 differently.
    # Apostrophes and inch marks change which ten products the store suggests.
    value = re.sub(r"[´`ʻʼ\u2018-\u201b\u2032\u2035]", "'", html.unescape(value))
    value = re.sub(r"[\u201c-\u201f\u2033\u2036]", '"', value)
    value = unicodedata.normalize("NFKD", value)
    value = "".join(c for c in value if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub(r"[\u2010-\u2015\u2212]", "-", value).casefold().split())


def suggestion_prices(item):
    values = (item.get("price_min"), item.get("price_max"))
    if all(isinstance(v, str) and re.fullmatch(r"[0-9]{1,8}(?:\.[0-9]{1,2})?", v) for v in values):
        low, high = map(Decimal, values)
        if 0 < low <= high:
            return money(low), money(high)
    return None, None


def suggestions(item):
    slug = handle(item["handle"])
    if text(item["url"]).partition("?")[0] != "/products/" + slug:
        raise ValueError("Suggestion link mismatch")
    low, high = suggestion_prices(item)
    vendor = item.get("vendor")
    return dict(name=text(item["title"]), handle=slug, url=PRODUCT + slug,
                vendor=vendor.strip() if isinstance(vendor, str) and vendor.isprintable() and vendor.strip() else None,
                price_min_aud=low, price_max_aud=high,
                available=item.get("available") if isinstance(item.get("available"), bool) else None)


def money(price):
    if type(price) not in (int, float, Decimal) or not re.fullmatch(r"\d+(?:\.\d{1,2})?", str(price)) or price < 0:
        raise ValueError("Invalid price")
    return format(Decimal(str(price)), ".2f")


def option_labels(chunk):
    fields = re.findall(r"^\s*pdpgriddata:\s*(.*?),\s*$", chunk, re.M)
    if not fields:
        return {}
    try:
        raw, = fields
        pairs = json.loads(raw, object_pairs_hook=unique_fields)
        if isinstance(pairs, list):
            return unique_fields([(text(pair["label"]), text(pair["value"])) for pair in pairs])
    except (ValueError, KeyError, TypeError):
        pass
    return None


def single_options(body, url):
    # Standalone variants show the labels directly after the product title.
    body = visible_html(body)
    path = re.escape(urlsplit(url).path)
    blocks = re.findall(r'<a href="' + path + r'" class="product__title">(?:(?!</a>).)*</a>\s*<dl>(.*?)</dl>',
                        body, re.S)
    if len(blocks) != 1:
        return {}
    pairs = re.findall(r'<div class="product-option">\s*<dt>([^<]+):\s*</dt>\s*<dd>([^<]+)</dd>\s*</div>',
                       blocks[0])
    if len(pairs) != blocks[0].count('class="product-option"'):
        return None
    try:
        return unique_fields([(text(html.unescape(k)), text(html.unescape(v))) for k, v in pairs])
    except ValueError:
        return None


def store_page(body, url):
    if "</html>" not in body or re.search(r"""<(?:link|a)\b[^>]*\srel\s*=\s*(?:['"][^'"]*?\b)?next\b""", body, re.I):
        raise ValueError("Incomplete or paginated product page")
    products = []
    for script in re.findall(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', body, re.S):
        doc = json.loads(script, parse_float=Decimal, object_pairs_hook=unique_fields)
        if isinstance(doc, dict) and doc.get("@type") == "Product":
            products.append(doc)
    product, = products
    if product["url"] != url:
        raise ValueError("Product URL mismatch")
    canonical, = re.findall(r'<link rel="canonical" href="([^"]+)"', body)
    if not canonical.startswith(PRODUCT) or PRODUCT + handle(canonical[len(PRODUCT):]) != canonical:
        raise ValueError("Unexpected product family link")
    # Family pages publish a second, labelled list. Join only by a unique SKU.
    grid = {}
    chunks = re.split(r"\{productid:\s*", body)[1:]
    for chunk in chunks:
        chunk = chunk[:12000]
        match = re.match(r'\d+,\s*variantid: \d+,\s*sku: "([^"]+)",[^\n]*\n\s*title: (.+?),\s*\n'
                         r'\s*price: "\$([\d,.]+)",.*?\n\s*available: (true|false),', chunk, re.S)
        if match:
            sku, title, price, available = match.groups()
            try:
                entry = (text(json.loads(title)), price.replace(",", ""), available == "true",
                         option_labels(chunk[:match.end()]))
            except ValueError:
                entry = None
            grid[sku] = entry if sku not in grid else None
    return product, canonical, grid, len(chunks)


def offer(item, product, grid, grid_count):
    url = text(item["url"])
    if not url.startswith(PRODUCT) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,254}(?:\?variant=\d+)?", url[len(PRODUCT):]):
        raise ValueError("Invalid offer URL")
    if item["@type"] != "Offer" or item["priceCurrency"] != "AUD":
        raise ValueError("Invalid offer type or currency")
    availability = re.fullmatch(r"https?://schema.org/(InStock|OutOfStock)", text(item["availability"]))
    if not availability:
        raise ValueError("Unknown availability")
    price = money(item["price"])
    sku = text(item["sku"])
    name = text(product["name"])
    issues = []
    options = {}
    if sku in grid:
        if not grid[sku]:
            raise ValueError("Missing or ambiguous option in product grid")
        name, amount, available, options = grid[sku]
        if amount != price or available != (availability[1] == "InStock"):
            raise ValueError("Grid price or availability disagrees with offer")
        if options is None:
            issues.append("Unverified option labels")
    elif grid_count or url.partition("?")[0] != product["url"]:
        issues.append("Option name unknown, showing family name")
    if price == "0.00":
        issues.append("Zero listed price, purchase price unconfirmed")
    return dict(name=name, sku=sku, price_aud=price, availability=availability[1], url=url, issues=issues,
                options=options or {})


def entry_name(item, pos):
    if isinstance(item, dict):
        for key in ("sku", "title", "handle", "name"):
            label = item.get(key)
            if isinstance(label, str) and label.strip() and label.isprintable():
                return label.strip()[:200]
    return f"Entry {pos}"


def parse_rows(items, parse):
    if not isinstance(items, list):
        raise ValueError("Expected a list")
    rows, skipped, entries = [], [], []
    for pos, item in enumerate(items, 1):
        try:
            entries.append((pos, parse(item)))
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            skipped.append(dict(position=pos, name=entry_name(item, pos),
                                reason=str(exc) if isinstance(exc, ValueError) else "Invalid entry"))
    counts = Counter(row["url"] for _, row in entries)
    skus = Counter(row.get("sku") for _, row in entries)
    for pos, row in entries:
        if counts[row["url"]] != 1 or ("sku" in row and skus[row["sku"]] != 1):
            skipped.append(dict(position=pos, name=entry_name(row, pos), reason="Repeated URL or SKU"))
        else:
            rows.append(row)
    if not rows:
        raise ValueError("No verifiable listings")
    return rows, skipped


def fetch(url, *, as_json=True):
    raw, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={HOST}, timeout=15 if as_json else 18,
        max_bytes=2_000_000 if as_json else 6_000_000,
        accept="application/json,*/*" if as_json else "*/*", expect_json=as_json)
    if request_key(final) != request_key(url):
        raise ValueError("Redirect changed the requested resource or parameters")
    body = raw.decode("utf-8-sig")
    return json.loads(body, object_pairs_hook=unique_fields) if as_json else body


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("command", choices=["search", "product"])
    parser.add_argument("value", help="Search phrase or product handle or clean product URL")
    parser.add_argument("--literal", action="store_true", help="Search using the original spelling and punctuation")
    parser.add_argument("--json", action="store_true")
    url = ROOT

    def fail(code, message, retry=None):
        return error_envelope(code, message, provenance(url, "MTB Direct Australia", licence=TERMS), retry_after=retry)

    try:
        args = parser.parse_args(argv)
        value = args.value.strip()
        search = args.command == "search"
        extra = {}
        if search:
            if not args.literal:
                value = search_text(value)
            if not 1 <= len(value) <= 100 or not any(c.isalnum() for c in value):
                raise Invalid("Enter 1 to 100 characters including a letter or digit")
            url = ROOT + "search/suggest.json?" + urlencode({
                "q": value, "resources[type]": "product", "resources[limit]": LIMIT})
            data = fetch(url)
            items = data["resources"]["results"]["products"]
            if not isinstance(items, list) or len(items) > LIMIT:
                raise ValueError("Unexpected product suggestion list")
            if "error" in data or "errors" in data:
                raise ValueError("Suggestion request failed")
            if data == {"resources": {"results": {"products": []}}}:
                rows, skipped = [], []
            else:
                rows, skipped = parse_rows(items, suggestions)
            extra.update(scope="Predictive suggestions only, up to 10. Verify prices and availability on the product page.")
            if not items:
                extra["scope"] += " No suggestions listed. Catalogue coverage unknown."
            complete = False
        else:
            if args.literal:
                raise Invalid("--literal is for search only")
            try:
                url = PRODUCT + handle(value.removeprefix(PRODUCT))
            except ValueError:
                raise Invalid("Use a handle or clean MTB Direct Australia product URL without parameters")
            body = fetch(url, as_json=False)
            product, family, grid, count = store_page(body, url)
            items = product["offers"]
            rows, skipped = parse_rows(items, lambda item: offer(item, product, grid, count))
            if not count and len(items) == 1 and rows[0]["url"].partition("?")[0] == url:
                options = single_options(body, url)
                if options is None:
                    rows[0]["issues"].append("Unverified option labels")
                else:
                    rows[0]["options"] = options
            complete = not skipped and (not count or (count == len(items) and set(grid) == {r["sku"] for r in rows}))
            extra.update(scope="Offers embedded on this page only.", canonical_url=family,
                         grid_options=count or None, product_name=text(product["name"]))
        meta = provenance(url, "MTB Direct Australia", licence=TERMS)
        meta.update(**extra, warning=WARNING, returned=len(rows), listed=len(items),
                    total=None if search else len(items), paging_complete=complete,
                    partial=not complete or any(row.get("issues") for row in rows),
                    skipped=skipped, skipped_count=len(skipped))
        return result_envelope(rows, meta)
    except Invalid as exc:
        return fail(2, str(exc))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if exc.status == 404 and not exc.limited and url.startswith(PRODUCT):
            return fail(2, "Product not found")
        return fail(code, f"network error: {exc}", exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
        return fail(6, f"Cannot verify MTB Direct data ({exc})")


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(m["source_url"], doc["error"]["message"], file=sys.stderr)
    else:
        print(m["source_url"], m["retrieved_at"], m["scope"])
        print(m["warning"])
        print("{returned} of {listed} listed | partial {partial} | paging complete {paging_complete}".format(**m))
        if m["skipped"]:
            print("Skipped", m["skipped_count"], m["skipped"])
        if "canonical_url" in m:
            print("Canonical page", m["canonical_url"], "| grid options", m["grid_options"] or "unknown")
        for r in doc["results"]:
            print(r["name"], r["url"], sep=" | ")
            if "sku" in r:
                print(" ", r["sku"], "AUD", r["price_aud"], r["availability"], *r["issues"])
                for label, value in r["options"].items():
                    print(" ", label, "|", value)
            else:
                low, high = r["price_min_aud"], r["price_max_aud"]
                price = "AUD " + (low if low == high else f"{low}–{high}") if low else "Price unknown"
                status = {True: "available", False: "unavailable", None: "availability unknown"}[r["available"]]
                print(" ", r["vendor"] or "", price, status)
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
