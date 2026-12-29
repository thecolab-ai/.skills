#!/usr/bin/env python3
"""Find Alternative Brewing products and read their published offers."""
import html
import unicodedata
import argparse
from collections import Counter
from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo
from html import unescape
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qs, urlencode, urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "alternativebrewing.com.au"
ROOT = f"https://{HOST}/"
PRODUCT = ROOT + "products/"
TERMS = "Alternative Brewing. No open licence identified."
WARNING = ("Offer flags may include pre-orders. Physical stock, timing, checkout price and shipping unknown. "
           "Variant timestamps can reflect page load. Price and availability change times unknown.")
LIMIT = 10


def plain(text, *, dash=" "):
    """Fold typography, keeping hyphens when comparing SKU fragments."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", dash, text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def text(value):
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError("Missing or unreadable text")
    return value.strip()


def handle(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,254}", value):
        raise ValueError("Expected a product handle")
    return value


def optional_text(value):
    if isinstance(value, str) and "\ufffd" not in value:
        return value.strip() or None
    return None


def suggestions(item):
    slug = handle(item["handle"])
    if item["url"].partition("?")[0] != "/products/" + slug:
        raise ValueError("Suggestion link mismatch")
    return dict(name=text(item["title"]), handle=slug, url=PRODUCT + slug,
                vendor=optional_text(item.get("vendor")), product_type=optional_text(item.get("type")))


def offers(body, url):
    if "</html>" not in body:
        raise ValueError("Truncated product page")
    products = []
    for script in re.findall(r'<script[^>]+type="application/ld\+json"[^>]*>(.*?)</script>', body, re.S):
        if '"offers"' in script:
            doc = json.loads(script)
            if isinstance(doc, dict) and doc.get("@type") == "Product":
                products.append(doc)
    product, = products
    canonical, = re.findall(r'<link rel="canonical" href="([^"]+)"', body)
    currency, = re.findall(r'Shopify.currency = (.*?);', body)
    if json.loads(currency)["active"] != "AUD":
        raise ValueError("Storefront did not return AUD")
    if canonical != url or product["url"] != url.removeprefix(ROOT.rstrip("/")):
        raise ValueError("Product page mismatch")
    return product["offers"]


def option(item, offer, url, today):
    if offer["@type"] != "Offer" or offer["priceCurrency"] != "AUD":
        raise ValueError("Expected AUD offer")
    sku, name = text(item["sku"]), text(item["title"])
    if text(offer["sku"]) != sku or unescape(text(offer["name"])) != name:
        raise ValueError("Option or SKU mismatch")
    flag = re.fullmatch(r"https://schema.org/(InStock|OutOfStock|PreOrder|BackOrder)", text(offer["availability"]))
    if not flag:
        raise ValueError("Unknown offer flag")
    amount = text(offer["price"])
    if not re.fullmatch(r"(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)\.[0-9]{2}", amount):
        raise ValueError("Invalid offer price")
    price = amount.replace(",", "")
    if item["price_currency"] != "AUD" or Decimal(price) <= 0 or price != item["price"]:
        raise ValueError("Invalid or conflicting price")
    until = date.fromisoformat(text(offer["priceValidUntil"]))
    if until < today:
        raise ValueError("Expired offer")
    compare = optional_text(item.get("compare_at_price"))
    if (item.get("compare_at_price_currency") != "AUD" or not compare
            or not re.fullmatch(r"[0-9]+\.[0-9]{2}", compare) or Decimal(compare) <= 0):
        compare = None
    return dict(option=name, sku=sku, price_aud=price, compare_at_price_aud=compare,
                offer_flag=flag[1], updated_at=None,
                price_valid_until=until.isoformat(), url=ROOT.rstrip("/") + url + "&currency=AUD")


def identity(pos, item):
    item = item if isinstance(item, dict) else {}
    name = optional_text(item.get("title")) or optional_text(item.get("name"))
    return dict(position=pos, name=name or optional_text(item.get("handle")) or f"entry {pos}",
                sku=optional_text(item.get("sku")))


def rows(items, parse, key):
    if not isinstance(items, list):
        raise ValueError("Expected a list")
    skipped, parsed = [], []
    for pos, item in enumerate(items, 1):
        try:
            parsed.append((pos, parse(item)))
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            skipped.append(dict(identity(pos, item), reason=str(exc) if isinstance(exc, ValueError) else "Invalid entry"))
    counts = Counter(row[key] for _, row in parsed)
    result = []
    for pos, row in parsed:
        if counts[row[key]] == 1:
            result.append(row)
        else:
            skipped.append(dict(identity(pos, items[pos - 1]), reason="Duplicate " + key))
    if not result:
        raise ValueError("No verifiable listings")
    return result, skipped


def variants(data, url, listed):
    slug = url[len(PRODUCT):]
    if data["handle"] != slug or type(data["id"]) is not int or data["id"] <= 0:
        raise ValueError("Product feed mismatch")
    items = data["variants"]
    if not isinstance(listed, list) or not isinstance(items, list):
        raise ValueError("Expected offers and variants")
    index = {}
    for pos, offer in enumerate(listed, 1):
        if isinstance(offer, dict) and isinstance(offer.get("url"), str):
            index.setdefault(offer["url"], []).append((pos, offer))
    counts = Counter(i["id"] for i in items if isinstance(i, dict) and type(i.get("id")) is int)
    today = datetime.now(ZoneInfo("Australia/Brisbane")).date()
    matched = set()

    def parse(item):
        vid = item["id"]
        if type(vid) is not int or vid <= 0 or counts[vid] != 1:
            raise ValueError("Invalid or repeated variant ID")
        if type(item["product_id"]) is not int or item["product_id"] != data["id"]:
            raise ValueError("Variant belongs to another product")
        link = f"/products/{slug}?variant={vid}"
        if len(index.get(link, [])) != 1:
            raise ValueError("Missing or repeated offer")
        pos, offer = index[link][0]
        matched.add(pos)
        return option(item, offer, link, today)

    result, skipped = rows(items, parse, "sku")
    unmatched = sorted(set(range(1, len(listed) + 1)) - matched)
    return result, skipped, unmatched


def fetch(url, *, as_json):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15 if as_json else 18,
                                        max_bytes=2_000_000 if as_json else 5_000_000,
                                        accept="application/json,*/*" if as_json else "*/*", expect_json=as_json)
    target, requested = urlsplit(final), urlsplit(url)
    if (target._replace(query="").geturl().rstrip("/") != requested._replace(query="").geturl()
            or parse_qs(target.query, keep_blank_values=True) != parse_qs(requested.query)):
        raise ValueError("Redirect changed product, search or currency")
    body = raw.decode("utf-8")
    return json.loads(body) if as_json else body


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("command", choices=["search", "product"])
    parser.add_argument("value", help="Search phrase or product handle or clean product URL")
    parser.add_argument("--find", help="Product only, substring of option or SKU")
    parser.add_argument("--json", action="store_true")
    url = ROOT
    body = None

    def fail(code, message, retry=None):
        return error_envelope(code, message, provenance(url, "Alternative Brewing", licence=TERMS), retry_after=retry)

    try:
        args = parser.parse_args(argv)
        value = args.value.strip()
        search = args.command == "search"
        query = plain(args.find, dash="-") if args.find is not None else None
        if query is not None and (search or not query):
            raise Invalid("Use --find with a nonempty product option or SKU on product only")
        extra = {}
        if search:
            # A literal catalogue hyphen can narrow the store's suggestions.
            phrase = plain(value, dash="-" if "-" in value else " ")
            if not 1 <= len(value) <= 100 or not any(c.isalnum() for c in phrase):
                raise Invalid("Enter 1 to 100 characters including a letter or digit")
            url = ROOT + "search/suggest.json?" + urlencode({
                "q": phrase, "resources[type]": "product", "resources[limit]": LIMIT})
            data = fetch(url, as_json=True)
            items = data["resources"]["results"]["products"]
            if data == {"resources": {"results": {"products": []}}}:
                result, skipped = [], []
            else:
                result, skipped = rows(items, suggestions, "handle")
            extra.update(scope="Predictive suggestions only, up to 10. Check the product for prices.")
            if not result:
                extra["scope"] += " No suggestions listed. Catalogue availability unknown."
            complete = False
        else:
            try:
                page = PRODUCT + handle(value.removeprefix(PRODUCT))
                url = page + "?currency=AUD"
            except ValueError:
                raise Invalid("Use a handle or clean Alternative Brewing product URL without parameters")
            body = fetch(url, as_json=False)
            listed = offers(body, page)
            feed = page + ".json?currency=AUD"
            data = fetch(feed, as_json=True)["product"]
            items = data["variants"]
            result, skipped, unmatched = variants(data, page, listed)
            complete = not skipped and not unmatched
            extra.update(scope="Online offers for this product only.", product=text(data["title"]),
                         vendor=optional_text(data.get("vendor")), product_type=optional_text(data.get("product_type")),
                         latest_data=None,
                         variants_url=feed, offers=len(listed),
                         unmatched_offers=[identity(pos, listed[pos - 1]) for pos in unmatched],
                         unmatched_offer_positions=unmatched)
        verified = len(result)
        if query:
            label = plain(args.find)
            result = [r for r in result if query in plain(r["sku"], dash="-") or query in plain(r["sku"])
                      or (label and (label in plain(r["option"]) or label in plain(r["option"].replace(" / ", " "))))]
            if not result:
                if not complete:
                    raise ValueError("No verified match on incomplete product")
                raise Invalid("No matching option or SKU")
        meta = provenance(url, "Alternative Brewing", licence=TERMS)
        meta.update(**extra, warning=WARNING, returned=len(result), verified=verified, listed=len(items),
                    total=None if search else len(items), paging_complete=complete, partial=not complete,
                    skipped=skipped, skipped_count=len(skipped))
        return result_envelope(result, meta)
    except Invalid as exc:
        return fail(2, str(exc))
    except nzfetch.FetchError as exc:
        if exc.status == 404 and not exc.limited and url.startswith(PRODUCT) and body is None:
            return fail(2, "Product not found")
        return fail(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}", exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
        return fail(6, f"Cannot verify Alternative Brewing data ({exc})")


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
        print("{returned} returned | {verified}/{listed} verified | partial {partial} | paging complete {paging_complete}".format(**m))
        if m["skipped"]:
            print("Skipped", m["skipped_count"], m["skipped"])
        if "product" in m:
            print(m["product"], m["vendor"] or "", m["product_type"] or "", m["variants_url"])
            print("Offers", m["offers"], "unmatched positions", m["unmatched_offer_positions"])
            if m["unmatched_offers"]:
                print("Unmatched offers", len(m["unmatched_offers"]), m["unmatched_offers"])
        for r in doc["results"]:
            if "sku" in r:
                print("{option} | {sku} | AUD {price_aud} | offer {offer_flag} | price valid through {price_valid_until} | {url}".format(**r))
                if r["compare_at_price_aud"]:
                    print("  Store comparison price AUD", r["compare_at_price_aud"])
            else:
                print(" | ".join(x for x in (r["name"], r["vendor"], r["product_type"], r["handle"], r["url"]) if x))
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
