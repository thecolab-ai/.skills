#!/usr/bin/env python3
"""Read EcoFlow Australia's portable power station collection, including bundles."""
import html
import argparse
from collections import Counter
from datetime import datetime, timezone, timedelta
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qs, urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "au.ecoflow.com"
ROOT = f"https://{HOST}"
URL = ROOT + "/collections/portable-power-stations/products.json"
OWNER = "EcoFlow Australia"
TERMS = "© EcoFlow AU. All rights reserved."
NOTICE = ("Australian collection feed only. Feed timestamps can be page load times. Price and stock update dates unknown. "
          "Online flags do not guarantee stock or eligibility. Check bundle, member and refurbished labels. "
          "Compare-at prices do not establish savings.")
PAGE_SIZE = 50


def plain(text, *, sku=False):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    # Trim padding first. A dash at either end of a SKU query is still a separator.
    text = re.sub("[-\u2010-\u2015\u2212]", " ", text.strip()).casefold()
    text = re.sub(r"\s+", " ", text)
    return text if sku else text.strip()


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(
        url, accept="application/json,*/*", expect_json=True,
        allowed_hosts={HOST}, max_bytes=4_000_000, timeout=16)
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.netloc.lower() != requested.netloc.lower()
            or actual.path.rstrip("/") != requested.path.rstrip("/")
            or parse_qs(actual.query, keep_blank_values=True) != parse_qs(requested.query, keep_blank_values=True)):
        raise ValueError("Unexpected redirect. Requested path or parameters changed.")
    return json.loads(body.decode("utf-8"))


def fetch_all():
    products, seen = [], set()
    for page in range(1, 21):
        data = fetch(f"{URL}?limit={PAGE_SIZE}&page={page}")
        batch = data.get("products") if isinstance(data, dict) else None
        if not isinstance(batch, list) or len(batch) > PAGE_SIZE or "errors" in data or "error" in data:
            raise ValueError("Invalid collection page")
        if not batch:
            if set(data) != {"products"}:
                raise ValueError("Unexpected fields on empty collection page")
            return products, page
        ids = tuple(p.get("id") if isinstance(p, dict) else None for p in batch)
        signature = json.dumps(ids)
        if signature in seen:
            raise ValueError("Repeated collection page")
        seen.add(signature)
        products.extend(batch)
    raise ValueError("Collection paging limit reached")


def label(value):
    if not isinstance(value, str) or not value.strip() or re.search(r"[\ud800-\udfff\ufffd]", value):
        raise ValueError("Missing or unreadable label")
    return value.strip()


def identifier(item):
    key = item.get("id") if isinstance(item, dict) else None
    return key if type(key) is int and key > 0 else None


def price(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]+\.[0-9]{2}", value):
        raise ValueError("Invalid price in dollars")
    return value


def variant(item, parent, now):
    if type(item["product_id"]) is not int or item["product_id"] != parent:
        raise ValueError("Variant belongs to a different product")
    if item.get("price_currency", "AUD") != "AUD" or item.get("compare_at_price_currency") not in (None, "", "AUD"):
        raise ValueError("Non-AUD price")
    key = identifier(item)
    row = dict(variant_id=key, option=label(item["title"]), price_aud=price(item["price"]))
    unknown = []
    for field, name, parse in (("compare_at_price", "compare_at_aud", price), ("sku", "sku", label)):
        try:
            row[name] = None if field == "compare_at_price" and item[field] is None else parse(item[field])
        except (KeyError, ValueError):
            row[name] = None
            unknown.append(name)
    if row["price_aud"] == "0.00":
        unknown.append("purchase_price")
    flag = item.get("available")
    row["online_available"] = flag if type(flag) is bool else None
    if row["online_available"] is None:
        unknown.append("online_available")
    updated = label(item["updated_at"])
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:[0-5]\d)", updated):
        raise ValueError("Invalid variant update time")
    stamp = datetime.fromisoformat(updated.replace("Z", "+00:00"))
    if stamp.tzinfo is None or stamp > now + timedelta(minutes=5):
        raise ValueError("Invalid variant update time")
    if now - stamp > timedelta(days=1):
        unknown.append("freshness")
    row["updated_at"] = updated
    return dict(row, unknown=unknown)


def folded(value):
    return plain(value)


def optional_label(item, field):
    try:
        return label(item.get(field)) if isinstance(item, dict) else None
    except ValueError:
        return None


def select(products, term, now, sku_term, exact_sku=False):
    counts = Counter(identifier(p) for p in products)
    variants = Counter(identifier(v) for p in products if isinstance(p, dict) and isinstance(p.get("variants"), list)
                       for v in p["variants"])
    rows, skipped = [], []
    for pos, product in enumerate(products, 1):
        parent = identifier(product)
        where = dict(product_position=pos, product_id=parent, product=optional_label(product, "title"))
        try:
            if parent is None or counts[parent] != 1:
                raise ValueError("Invalid or repeated product ID")
            name = label(product["title"])
            slug = label(product["handle"])
            if not re.fullmatch("[a-z0-9-]+", slug):
                raise ValueError("Unexpected product handle")
            options = product["variants"]
            if not isinstance(options, list) or not options:
                raise ValueError("Missing variants")
        except (KeyError, ValueError) as exc:
            skipped.append(dict(where, reason=str(exc)))
            continue
        for index, item in enumerate(options, 1):
            key = identifier(item)
            location = dict(where, variant_position=index, variant_id=key, option=optional_label(item, "title"))
            try:
                if key is None or variants[key] != 1:
                    raise ValueError("Invalid or repeated variant ID")
                row = variant(item, parent, now)
            except (ValueError, KeyError, OverflowError) as exc:
                skipped.append(dict(location, reason=str(exc)))
                continue
            sku = plain(row["sku"], sku=True)
            if exact_sku:
                matches = sku_term == sku
            else:
                matches = term == str(key) or sku_term in sku or term in folded(name) or term in folded(row["option"])
            if not matches:
                if not row["sku"]:
                    skipped.append(dict(location, reason="Unknown SKU"))
                continue
            rows.append(dict(row, product=name, product_id=parent, product_type=optional_label(product, "product_type"),
                             url=f"{ROOT}/products/{slug}?variant={key}"))
    if products and not rows and not skipped:
        raise Invalid("No matching SKU in collection" if exact_sku else
                      "No matching product, option, SKU or variant ID in collection")
    return rows, skipped, sum(variants.values())


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    filters = parser.add_mutually_exclusive_group()
    filters.add_argument("--search", help="Part of a product, option or SKU, or a full variant ID")
    filters.add_argument("--sku", help="Full SKU only, including any repeated listings")
    parser.add_argument("--json", action="store_true")

    def fail(code, message, retry=None):
        return error_envelope(code, message, provenance(URL, OWNER, licence=TERMS), retry_after=retry)

    try:
        args = parser.parse_args(argv)
        query = args.search if args.sku is None else args.sku
        term = folded(query)
        if query is not None and not term:
            raise Invalid("Search cannot be empty")
        products, pages = fetch_all()
        rows, skipped, checked = select(products, term, datetime.now(timezone.utc), plain(query, sku=True),
                                        exact_sku=args.sku is not None)
        meta = provenance(URL, OWNER, licence=TERMS)
        meta["latest_data"] = None
        meta.update(products=len(products), pages=pages, paging_complete=True, variants_checked=checked,
                    total=len(rows), returned=len(rows), skipped_count=len(skipped), skipped=skipped,
                    partial=bool(skipped or any(r["unknown"] for r in rows)), notice=NOTICE if products else "No products listed. Availability unknown. " + NOTICE)
        if skipped and not rows:
            return error_envelope(6, "No verifiable matches in incomplete collection", meta)
        return result_envelope(rows, meta)
    except Invalid as exc:
        return fail(2, str(exc))
    except nzfetch.UnexpectedReply as exc:
        return fail(6, f"Cannot verify EcoFlow collection: {exc}", exc.retry_after)
    except nzfetch.FetchError as exc:
        return fail(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}", exc.retry_after)
    except (ValueError, OverflowError) as exc:
        return fail(6, f"Cannot verify EcoFlow collection: {exc}")


def main(argv):
    result = lookup(argv)
    m = result["meta"]
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(URL, result["error"]["message"], file=sys.stderr)
        if m.get("skipped"):
            print("Skipped", m["skipped_count"], m["skipped"], file=sys.stderr)
    else:
        print(URL, "retrieved", m["retrieved_at"], TERMS)
        print(m["notice"])
        print("{returned} matches | {products} products | {variants_checked} options | paging complete".format(**m))
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], m["skipped"])
        for row in result["results"]:
            print("{product} | feed type {product_type} | {option} | SKU {sku} | AUD {price_aud} | compare-at AUD {compare_at_aud} | "
                  "online flag {online_available} | feed timestamp {updated_at}".format(
                      **{k: v if v is not None else "unknown" for k, v in row.items()}))
            print(row["url"])
            if row["unknown"]:
                print("Unknown", ", ".join(row["unknown"]))
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
