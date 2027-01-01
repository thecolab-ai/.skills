#!/usr/bin/env python3
"""Read Feed Central NZ prices and pickup and preorder conditions."""
import argparse
from html import unescape
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qs, quote, urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import html
import unicodedata
import nzfetch

SITE = "https://feedcentral.co.nz"
HOSTS = ("feedcentral.co.nz",)
OWNER = "Feed Central"
TERMS = SITE + "/pages/terms-conditions"
NOTE = ("Personal use only. NZD per listed variant including GST. Online flags do not establish "
        "online ordering, physical stock or delivery. Only tags and standalone pickup/preorder labels checked. Product update "
        "dates unknown. Zero prices are unknown.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def text(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("blank or missing text field")
    return " ".join(value.split())


def valid_handle(value):
    return isinstance(value, str) and re.fullmatch(r"[a-z0-9®™-]+", value) is not None


def check_url(url, final):
    expected, actual = urlsplit(url), urlsplit(final)
    query = parse_qs(actual.query, keep_blank_values=True, strict_parsing=True)
    if (actual.scheme != expected.scheme or actual.netloc.lower() != expected.netloc
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or query != parse_qs(expected.query, keep_blank_values=True)):
        raise ValueError("Redirect changed the requested page or search")


def fetch_text(url):
    data, _, final = nzfetch.fetch_bytes(url, allowed_hosts=HOSTS, timeout=18, max_bytes=1_500_000)
    check_url(url, final)
    return data.decode("utf-8-sig")


def fetch_json(url):
    data, _, final = nzfetch.fetch_bytes(url, accept="application/json,*/*", expect_json=True,
                                         allowed_hosts=HOSTS, timeout=15)
    check_url(url, final)
    return json.loads(data.decode("utf-8-sig"))


def page(url, size, index):
    data = fetch_json(f"{url}?limit={size}&page={index}")
    if not isinstance(data, dict) or data.get("next") or "error" in data:
        raise ValueError("Unexpected product continuation or error")
    if data.get("products") == [] and set(data) != {"products"}:
        raise ValueError("Unverified empty product page")
    rows = data["products"]
    if not isinstance(rows, list) or len(rows) > size:
        raise ValueError("unexpected product page")
    return rows


def variant(product, item):
    key, variant_id = product["handle"], item["id"]
    if (type(variant_id) is not int or variant_id <= 0 or type(product["id"]) is not int
            or type(item["product_id"]) is not int or product["id"] != item["product_id"]
            or type(item["available"]) is not bool):
        raise ValueError("invalid product, variant or availability")
    sku = item.get("sku")
    if sku is not None and not isinstance(sku, str):
        raise ValueError("unexpected SKU")
    price = item["price"]
    if not isinstance(price, str) or not re.fullmatch(r"[0-9]+\.[0-9]{2}", price):
        raise ValueError("unexpected NZD price")
    label = text(item["title"])
    vendor = product.get("vendor")
    return {"title": text(product["title"]), "variant": label if label != "Default Title" else None,
            "vendor": text(vendor) if isinstance(vendor, str) and vendor.strip() else None,
            "sku": (sku or "").strip() or None, "price_nzd": None if not price.strip("0.") else price,
            "available_online": item["available"], "updated_at": None,
            "url": f"{SITE}/products/{quote(key, safe='')}?variant={variant_id}"}


def restrictions(body):
    if not isinstance(body, str):
        raise ValueError("Missing or invalid description")
    labels = []
    for block in re.split(r"</?(?:p|br|div|li)\b[^>]*>|\n", body, flags=re.I):
        label = " ".join(unescape(re.sub(r"<[^>]*>", "", block)).split())
        if re.fullmatch(r"(?:pick ?up|pre ?order) only[.!]?", plain(label)):
            labels.append(label)
    return labels


def products(url):
    html = fetch_text(url)
    html = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", html, flags=re.I | re.S)
    canonical, = re.findall(r'<link rel="canonical" href="([^"]+)"', html)
    check_url(url, canonical)
    if not html.rstrip().endswith("</html>"):
        raise ValueError("Incomplete or unexpected collection page")
    count, = re.findall(r'<p class="products-count text-small">\s*(\d+) products?\s*</p>', html, re.I)
    total = int(count)
    if not total and ('<div class="collection__empty empty__state-box">' not in html
                      or '<h4 class="empty__state-heading">No product found</h4>' not in html):
        raise ValueError("Missing storefront empty message")
    if not total and re.search(r"""rel\s*=\s*(?:['"](?:[^'"<>]*\s)?)?next|[?&]page=|/products/|unavailable|unable to load|maintenance|data-product-id=""", html, re.I):
        raise ValueError("Inconsistent empty collection")
    if not 0 <= total <= 500:
        raise ValueError("Invalid or oversized storefront collection")
    seen, handles, variants = set(), set(), {}
    skipped = []
    for index in range(1, max(1, (total + 49) // 50) + 1):
        batch = page(url + "/products.json", 50, index)
        if len(batch) != min(50, total - (index - 1) * 50):
            raise ValueError(f"Storefront and feed disagree, expected {total} products across all pages")
        for pos, product in enumerate(batch, (index - 1) * 50 + 1):
            title = product.get("title") if isinstance(product, dict) else None
            name = title.strip() if isinstance(title, str) and title.strip() else "(untitled)"
            # Either identifier can reveal overlap even if the rest of the row is damaged.
            product_id = product.get("id") if isinstance(product, dict) else None
            key = product.get("handle") if isinstance(product, dict) else None
            valid_id = type(product_id) is int and product_id > 0
            valid_key = valid_handle(key)
            if (valid_id and product_id in seen) or (valid_key and key in handles):
                raise ValueError("Duplicate product or repeated page")
            if valid_id:
                seen.add(product_id)
            if valid_key:
                handles.add(key)
            try:
                if not valid_id:
                    raise ValueError("invalid product ID")
                if not valid_key:
                    raise ValueError("unexpected Feed Central handle")
                text(title)
                if not isinstance(product["variants"], list) or not 1 <= len(product["variants"]) < 100:
                    raise ValueError("missing or potentially incomplete variant list")
                tags = product["tags"]
                if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
                    raise ValueError("Missing or invalid product tags")
                pickup = next((t for t in tags if plain(t) in ("pick up only", "pickup only")), None)
                preorder = next((t for t in tags if plain(t) in ("pre order only", "preorder only")), None)
                notes = restrictions(product["body_html"])
            except (ValueError, KeyError, TypeError) as exc:
                skipped.append(f"product {pos} {name}: {exc}")
                continue
            for number, item in enumerate(product["variants"], 1):
                label = item.get("title") if isinstance(item, dict) else None
                context = f"product {pos}, variant {number} {name} ({label or 'unnamed'})"
                try:
                    result = variant(product, item)
                except (ValueError, KeyError, TypeError) as exc:
                    skipped.append(f"{context}: {exc}")
                    continue
                result.update(pickup_tag=pickup, preorder_tag=preorder, description_restrictions=notes,
                              availability_warning="Pickup tag. Store may show IN-STORE ONLY even "
                              "with a true online flag." if pickup else None)
                variants.setdefault(item["id"], []).append((context, result))
    results = []
    for copies in variants.values():
        first = copies[0][1]
        if any(row != first for _, row in copies[1:]):
            skipped.extend(f"{context}: conflicting variant ID" for context, _ in copies)
        else:
            results.append(first)
            skipped.extend(f"{context}: duplicate variant" for context, _ in copies[1:])
    return results, total, skipped


def read(argv):
    meta = provenance(SITE, OWNER)
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("collection", choices=("hay-chaff", "livestock", "horse-feed"))
    parser.add_argument("--query", help="require every word in product title, vendor, option or SKU")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        terms = list(filter(None, map(plain, (args.query or "").split())))
        if args.query is not None and not any(c.isalnum() for term in terms for c in term):
            raise InvalidInput("Provide product words or a SKU")
        url = SITE + "/collections/" + args.collection
        meta = provenance(url, OWNER)
        rows, total, skipped = products(url)
        matches = []
        for row in rows:
            haystack = plain(" ".join(row[k] or "" for k in ("title", "variant", "vendor")))
            sku = plain(row["sku"])
            if all(word in sku or all(part in haystack for part in word.split())
                   for word in terms):
                matches.append(row)
        if not matches and skipped:
            meta.update(partial=True, skipped_count=len(skipped), skipped=skipped)
            return error_envelope(6, f"No verified match. Skipped {len(skipped)}: " + "; ".join(skipped), meta)
        if total and not matches:
            raise InvalidInput("No matching variants in this collection. Stock unknown.")
        meta = provenance(url, OWNER, licence="Personal use only")
        meta.update(latest_data=None, currency="NZD", gst_included=True, terms_url=TERMS, collection_products=total,
                    total=len(rows), returned=len(matches), paging_complete=True, scope=NOTE,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    latest_data_basis="Unknown product update date")
        if not total:
            meta["scope"] = "No products listed. Stock unknown. " + NOTE
        return result_envelope(matches, meta)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.UnexpectedReply:
        return error_envelope(6, "Invalid Feed Central product JSON", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"Feed Central unavailable: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
        return error_envelope(6, f"Feed Central catalogue error: {exc}", meta)


def main(argv):
    data = read(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        print(f"Feed Central | {m['returned']} of {m['total']} variants | {m['collection_products']} products, all pages")
        print(m["scope"])
        if m["partial"]:
            print("Partial results. Skipped", m["skipped_count"], *m["skipped"])
        print(m["source_url"], "retrieved", m["retrieved_at"])
        print(TERMS)
        for r in data["results"]:
            amount = "NZD " + r["price_nzd"] if r["price_nzd"] else "price unknown"
            print(f"{r['title']} | {r['variant'] or 'standard'} | SKU {r['sku'] or 'unknown'} | {amount}")
            details = [tag for tag in (r["preorder_tag"], r["pickup_tag"]) if tag]
            if r["vendor"]:
                details.append("Vendor " + r["vendor"])
            if r["availability_warning"]:
                details.append(r["availability_warning"])
            notes = r["description_restrictions"]
            details.extend("Description: " + label for label in notes)
            if not r["pickup_tag"] and not any(plain(label).startswith("pick") for label in notes):
                details.append("delivery unknown")
            print(f"Online flag {r['available_online']}", *details, "update unknown", sep=" | ")
            print(r["url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
