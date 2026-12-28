#!/usr/bin/env python3
"""Find KitchenAid Australia products and read their published offers."""
import html
import unicodedata
import argparse
from collections import Counter
from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qsl, urlencode, urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "kitchenaid.com.au"
ROOT = f"https://{HOST}/"
PRODUCT = ROOT + "products/"
TERMS = "KitchenAid Australia website terms. Personal, non-commercial use only."
WARNING = ("No price or stock update time. Online availability may change and does not confirm warehouse stock, "
           "delivery, compatibility or checkout price.")
LIMIT = 10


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


def plain(text, *, keep_hyphens=False):
    """Normalise pasted text, preserving ASCII hyphens for store search ranking."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    text = re.sub("[\u2010-\u2015\u2212]", " ", text)
    if not keep_hyphens:
        text = text.replace("-", " ")
    return " ".join(text.casefold().split())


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
    if value.startswith("backorder"):
        raise ValueError("Unsupported path")
    return value


def suggestions(item):
    slug = handle(item["handle"])
    if item["url"].partition("?")[0] != "/products/" + slug:
        raise ValueError("Suggestion link mismatch")
    return dict(name=text(item["title"]), handle=slug, url=PRODUCT + slug)


def offers(body, url):
    if "</html>" not in body:
        raise ValueError("Truncated product page")
    products = []
    for script in re.findall(r'<script[^>]+type="application/ld\+json"[^>]*>(.*?)</script>', body, re.S):
        if '"offers"' in script:
            doc = json.loads(script, object_pairs_hook=unique_fields)
            if isinstance(doc, dict) and doc.get("@type") == "Product":
                products.append(doc)
    product, = products
    if product["url"] != url:
        raise ValueError("Product page mismatch")
    return product["offers"]


def option(item, offer, url, today):
    if offer["@type"] != "Offer" or offer["priceCurrency"] != "AUD":
        raise ValueError("Expected AUD offer")
    sku = text(item["sku"])
    if text(offer["sku"]) != sku or type(item["available"]) is not bool:
        raise ValueError("SKU mismatch or unknown availability")
    stock = "InStock" if item["available"] else "OutOfStock"
    if offer["availability"] != "https://schema.org/" + stock:
        raise ValueError("Conflicting availability")
    amount = text(offer["price"])
    if not re.fullmatch(r"[0-9]{1,9}(?:\.[0-9]{1,2})?", amount):
        raise ValueError("Invalid offer price")
    price = Decimal(amount)
    if type(item["price"]) is not int or price <= 0 or price * 100 != item["price"]:
        raise ValueError("Invalid or conflicting price")
    until = date.fromisoformat(text(offer["priceValidUntil"]))
    if until < today:
        raise ValueError("Expired offer")
    compare = item.get("compare_at_price")
    reference = None
    if type(compare) is int and item["price"] < compare < 100_000_000_000:
        reference = format(Decimal(compare) / 100, ".2f")
    return dict(option=text(item["title"]), sku=sku, price_aud=format(price, ".2f"),
                compare_at_price_aud=reference, availability=stock, price_valid_until=until.isoformat(), url=url)


def entry_name(item):
    if isinstance(item, dict):
        for field in ("title", "sku", "handle"):
            value = item.get(field)
            if isinstance(value, str) and value.strip():
                return value.strip()
    return None


def rows(items, parse, key):
    if not isinstance(items, list):
        raise ValueError("Expected a list")
    skipped, parsed = [], []
    for pos, item in enumerate(items, 1):
        try:
            parsed.append((pos, parse(item)))
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            skipped.append(dict(position=pos, reason=str(exc) if isinstance(exc, ValueError) else "Invalid entry"))
    counts = Counter(row[key] for _, row in parsed)
    result = []
    for pos, row in parsed:
        if counts[row[key]] == 1:
            result.append(row)
        else:
            skipped.append(dict(position=pos, reason="Duplicate " + key))
    if not result:
        raise ValueError("No verifiable listings")
    for skip in skipped:
        skip["name"] = entry_name(items[skip["position"] - 1])
    return result, skipped


def variants(data, url, listed):
    slug = url[len(PRODUCT):]
    if data["handle"] != slug or data["url"] != "/products/" + slug:
        raise ValueError("Product feed mismatch")
    items = data["variants"]
    if not isinstance(listed, list) or not isinstance(items, list):
        raise ValueError("Expected offers and variants")
    index = {}
    for pos, offer in enumerate(listed, 1):
        if isinstance(offer, dict) and isinstance(offer.get("url"), str):
            index.setdefault(offer["url"], []).append((pos, offer))
    counts = Counter(i["id"] for i in items if isinstance(i, dict) and type(i.get("id")) is int)
    today = datetime.now(ZoneInfo("Australia/Sydney")).date()
    matched = set()

    def parse(item):
        vid = item["id"]
        if type(vid) is not int or vid <= 0 or counts[vid] != 1:
            raise ValueError("Invalid or repeated variant ID")
        link = f"{url}?variant={vid}"
        if len(index.get(link, [])) != 1:
            raise ValueError("Missing or repeated offer")
        pos, offer = index[link][0]
        matched.add(pos)
        return option(item, offer, link, today)

    result, skipped = rows(items, parse, "sku")
    unmatched = sorted(set(range(1, len(listed) + 1)) - matched)
    return result, skipped, unmatched


def fetch(url, *, as_json=True):
    raw, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={HOST}, timeout=15 if as_json else 18,
        max_bytes=2_000_000 if as_json else 5_000_000,
        accept="application/json,*/*" if as_json else "*/*", expect_json=as_json)
    if request_key(final) != request_key(url):
        raise ValueError("Redirect changed the requested resource or parameters")
    body = raw.decode("utf-8-sig")
    return json.loads(body, object_pairs_hook=unique_fields) if as_json else body


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("command", choices=["search", "product"])
    parser.add_argument("value", help="Search phrase, product handle or product URL with optional ?variant=ID")
    parser.add_argument("--find", help="Product only, substring of option or SKU")
    parser.add_argument("--literal", action="store_true", help="Search only, send the trimmed phrase unchanged")
    parser.add_argument("--json", action="store_true")
    url = ROOT
    body = None

    def fail(code, message, retry=None):
        return error_envelope(code, message, provenance(url, "KitchenAid Australia", licence=TERMS), retry_after=retry)

    try:
        args = parser.parse_args(argv)
        value = args.value.strip()
        search = args.command == "search"
        if args.literal and not search:
            raise Invalid("Use --literal with search only")
        raw_query = args.find.strip().casefold() if args.find is not None else None
        if raw_query is not None and (search or not raw_query):
            raise Invalid("Use --find with a nonempty product option or SKU on product only")
        extra = {}
        variant = None
        if search:
            phrase = value if args.literal else plain(value, keep_hyphens=True)
            if len(value) > 100 or len(phrase) > 100 or not any(c.isalnum() for c in phrase):
                raise Invalid("Enter 1 to 100 characters including a letter or digit")
            url = ROOT + "search/suggest.json?" + urlencode({
                "q": phrase, "resources[type]": "product", "resources[limit]": LIMIT})
            data = fetch(url)
            items = data["resources"]["results"]["products"]
            if not isinstance(items, list) or len(items) > LIMIT:
                raise ValueError("Unexpected product suggestion list")
            if "errors" in data or "error" in data:
                raise ValueError("Suggestion service error")
            if data == {"resources": {"results": {"products": []}}}:
                result, skipped = [], []
            else:
                result, skipped = rows(items, suggestions, "handle")
            extra.update(scope="Predictive suggestions only, up to 10. Check the product for prices.")
            if not result:
                extra["scope"] = "No suggestions listed. Availability unknown. " + extra["scope"]
            complete = False
        else:
            if value.startswith(PRODUCT) and "?" in value:
                value, _, params = value.partition("?")
                if not re.fullmatch(r"variant=[1-9][0-9]*", params):
                    raise Invalid("Only ?variant=ID is supported on product URLs")
                variant = value + "?" + params
            try:
                url = PRODUCT + handle(value.removeprefix(PRODUCT))
            except ValueError:
                raise Invalid("Use a handle or KitchenAid Australia product URL with optional ?variant=ID")
            body = fetch(url, as_json=False)
            listed = offers(body, url)
            feed = url + ".js"
            data = fetch(feed)
            items = data["variants"]
            result, skipped, unmatched = variants(data, url, listed)
            complete = not skipped and not unmatched
            published = datetime.fromisoformat(text(data["published_at"]).replace("Z", "+00:00"))
            if not published.tzinfo:
                raise ValueError("Missing publication offset")
            extra.update(scope="Online offers for this product only.", product=text(data["title"]),
                         product_published_at=published.isoformat(), variants_url=feed, offers=len(listed),
                         unmatched_offer_positions=unmatched, unmatched_offer_count=len(unmatched),
                         unmatched_offers=[dict(position=i, name=entry_name(listed[i-1])) for i in unmatched])
        verified = len(result)
        if variant:
            result = [r for r in result if r["url"] == variant]
        if raw_query:
            query = plain(raw_query)
            result = [r for r in result if raw_query in r["sku"].casefold()
                      or (query and (query in plain(r["option"]) or query in plain(r["sku"])))]
        if (variant or raw_query) and not result:
            if not complete:
                raise ValueError("No verified match on incomplete product")
            raise Invalid("No matching variant, option or SKU")
        meta = provenance(url, "KitchenAid Australia", licence=TERMS)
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
        return fail(6, f"Cannot verify KitchenAid data ({exc})")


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
            print(m["product"], "published", m["product_published_at"], m["variants_url"])
            print("Offers", m["offers"], "unmatched", m["unmatched_offer_count"], m["unmatched_offers"])
        for r in doc["results"]:
            if "sku" in r:
                compare = f" | compare at AUD {r['compare_at_price_aud']}" if r["compare_at_price_aud"] else ""
                print(("{option} | {sku} | AUD {price_aud}" + compare +
                       " | {availability} | listed through {price_valid_until} | {url}").format(**r))
            else:
                print(r["name"], r["handle"], r["url"], sep=" | ")
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
