#!/usr/bin/env python3
"""Find Huffer NZ outlet sizes, prices and online availability."""
import unicodedata
import argparse
from collections import Counter
import html
import json
from pathlib import Path
import re
import sys
from datetime import datetime, timezone

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "www.huffer.co.nz"
BASE = "https://" + HOST + "/"
COLLECTION = BASE + "collections/outlet"
LIMIT = 250
FEED = COLLECTION + f"/products.json?limit={LIMIT}"


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def style_text(text):
    text = plain(text).replace("⁄", "/")
    text = re.sub(r"\bwomens\b", "wmns", text)
    # Product titles use slashes both as word separators and in fractions.
    return re.sub(r"\s*(?<!\d)/\s*|\s*/(?!\d)\s*", " ", text).strip()


def size_text(text):
    size = plain(text)
    return {"xxl": "2xl", "xxxl": "3xl", "one size": "one"}.get(size, size)


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def fetch_text(url, **options):
    raw, _, final = nzfetch.fetch_bytes(url, expect_json=False, **options)
    if final.removesuffix("/") != url:
        raise ValueError("Unexpected destination for requested page")
    return raw.decode("utf-8")


def fetch_json(url, **options):
    raw, _, final = nzfetch.fetch_bytes(url, expect_json=True, accept="application/json,*/*", **options)
    if final != url:
        raise ValueError("Unexpected destination for requested feed")
    return json.loads(raw.decode("utf-8"))


def collection_count(page):
    if 'Shopify.currency = {"active":"NZD"' not in page or "</html>" not in page:
        raise ValueError("unverified outlet or currency")
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.I | re.S)
    title, = re.findall(r"<title>(.*?)</title>", page, re.S)
    if " ".join(html.unescape(title).split()) != "OUTLET – Huffer":
        raise ValueError("wrong collection")
    totals = set(re.findall(r"data-results-count>\s*([0-9]+) Results?\s*</p>", page))
    if 'class="collection__empty ta-c"' in page:
        notice = re.findall(r'<div class="collection__empty ta-c">\s*<p[^>]*>([^<]+)</p>', page)
        if (notice != ["Sorry, there are no products in this collection"]
                or re.search(r"""data-results-count|rel\s*=\s*(?:['"](?:[^'"<>]*\s)?)?next|[?&]page=|/products/|data-pagination-item-count|"""
                             r"product-item__inner|data-product-id=|unavailable|unable to load", page, re.I)):
            raise ValueError("Inconsistent empty collection")
        return 0
    if len(totals) != 1 or not 0 < int(next(iter(totals))) < LIMIT:
        raise ValueError("missing, conflicting or paginated feed total")
    return int(totals.pop())


def amount(value):
    return re.fullmatch(r"[0-9]+\.[0-9]{2}", value) and value != "0.00"


def product_options(product):
    colour, size = product["options"]
    label, = colour["values"]
    if (colour["name"] not in ("Colour", "Color") or size["name"] != "Size"
            or (colour["position"], size["position"]) != (1, 2) or not label.strip()):
        raise ValueError("changed colour or size options")
    return size["values"], label


def variant(v, pid, handle, title, values, details, variant_ids):
    label, online_only = details
    vid, price, compare = v["id"], v["price"], v["compare_at_price"]
    updated = datetime.fromisoformat(v["updated_at"].replace("Z", "+00:00"))
    if (type(vid) is not int or vid <= 0 or variant_ids[vid] != 1 or v["product_id"] != pid
            or v["option1"] != label or v["option2"] not in values or v["option3"] is not None
            or v["title"] != label + " / " + v["option2"] or type(v["available"]) is not bool
            or not amount(price) or (compare is not None and not amount(compare))
            or updated.utcoffset() is None or updated > datetime.now(timezone.utc)):
        raise ValueError("invalid variant, price, time or availability")
    sku = v.get("sku")
    return dict(title=title, sku=sku if isinstance(sku, str) and sku.strip() else None,
                online_only_tag=online_only, colour=label, size=v["option2"], price_nzd=price,
                compare_at_nzd=compare, listed_available=v["available"],
                variant_updated_at=v["updated_at"],
                url=BASE + "products/" + handle + "?variant=" + str(vid))


def parse(data, expected, skipped=None):
    products = data["products"]
    if not isinstance(products, list) or set(data) != {"products"} or len(products) != expected:
        raise ValueError("collection and feed counts differ")
    if skipped is None:
        skipped = []
    # A repeated ID cannot identify a unique product or variant URL.
    ids = Counter(p["id"] for p in products if isinstance(p, dict) and type(p.get("id")) is int)
    handles = Counter(p["handle"] for p in products if isinstance(p, dict) and isinstance(p.get("handle"), str))
    variant_ids = Counter(v["id"] for p in products if isinstance(p, dict) and isinstance(p.get("variants"), list)
                          for v in p["variants"] if isinstance(v, dict) and type(v.get("id")) is int)
    rows = []
    for position, product in enumerate(products, 1):
        title = f"product {position}"
        try:
            if not product["title"].strip():
                raise ValueError("missing title")
            title = product["title"].strip()
            pid, handle, choices = product["id"], product["handle"], product["variants"]
            values, option = product_options(product)
            if (type(pid) is not int or pid <= 0 or ids[pid] != 1
                    or not re.fullmatch("[a-z0-9-]+", handle) or handles[handle] != 1
                    or not isinstance(choices, list) or not 0 < len(choices) < 100
                    or not isinstance(values, list) or not values or not all(v.strip() for v in values)
                    or len(values) != len(set(values))):
                raise ValueError("invalid product or options")
            tags = product.get("tags")
            details = option, isinstance(tags, list) and "ONLINE ONLY" in tags
        except (ValueError, KeyError, TypeError, AttributeError):
            skipped.append(title)
            continue
        # Competing prices for one option have no trustworthy first row.
        listed = Counter(v["option2"] for v in choices
                         if isinstance(v, dict) and isinstance(v.get("option2"), str))
        for number, v in enumerate(choices, 1):
            name = v.get("option2") if isinstance(v, dict) else None
            try:
                if not isinstance(name, str) or listed[name] != 1:
                    raise ValueError("invalid or duplicate option")
                row = variant(v, pid, handle, title, values, details, variant_ids)
            except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
                label = name if isinstance(name, str) and name else f"variant {number}"
                skipped.append(f"{title} / {label}")
                continue
            rows.append(row)
        if len(choices) < len(values):
            missing = [v for v in values if v not in listed]
            if len(missing) == len(values) - len(choices):
                skipped.extend(f"{title} / {v} (missing)" for v in missing)
            else:
                skipped.append(f"{title} (incomplete option list)")
    if expected and not rows:
        raise ValueError("No verifiable variants: " + ", ".join(skipped))
    return rows


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--style", help="product title substring")
    parser.add_argument("--colour", help="exact colour")
    parser.add_argument("--size", help="exact size label")
    parser.add_argument("--json", action="store_true")

    def meta():
        return provenance(FEED, "Huffer", licence="Copyright Huffer. No open licence identified.")

    try:
        args = parser.parse_args(argv)
        filters = (args.style, args.colour, args.size)
        if not any(filters) or any(v is not None and not plain(v) for v in filters):
            raise InputError("Provide non-empty --style, --colour or --size")
        style, colour, size = style_text(args.style), plain(args.colour), size_text(args.size)
        literal = plain(args.style)
        # Keep a slash at the edge of a search fragment significant (e.g. "1/").
        if literal.startswith(("/", "⁄")) or literal.endswith(("/", "⁄")):
            style = None
        options = dict(allowed_hosts=[HOST], timeout=15, max_bytes=2_000_000)
        count = collection_count(fetch_text(COLLECTION, **options))
        skipped = []
        rows = parse(fetch_json(FEED, **options), count, skipped)
        matches = [r for r in rows
                   if (literal in plain(r["title"]) or (style and style in style_text(r["title"])))
                   and (not colour or colour == plain(r["colour"]))
                   and (not size or size == size_text(r["size"]))]
        info = dict(meta(), collection_url=COLLECTION, products=count, variants=len(rows),
                    returned=len(matches), paging_complete=not skipped, price_date=None,
                    skipped_count=len(skipped), skipped=skipped, partial=bool(skipped),
                    note="Outlet only. Online listing flags, no branch quantities or checkout discounts. "
                         "Comparison prices are not price history. The feed timestamp does not date a price or stock change.")
        if not count:
            info["note"] = "No products listed. Stock unknown. " + info["note"]
        if skipped and not matches:
            return error_envelope(6, "Incomplete collection. Skipped: " + ", ".join(skipped), info)
        if count and not matches:
            raise InputError("No matching style, colour or size in Huffer NZ outlet")
        return result_envelope(matches, info)
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), meta(), retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Could not verify Huffer collection ({exc})", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print(info["returned"], "of", info["variants"], "variants in", info["products"], "products.", info["note"])
        if info["skipped"]:
            print("Partial. Skipped", info["skipped_count"], *info["skipped"])
        for row in data["results"]:
            print(row["title"], "•", row["colour"], "• size", row["size"], "• NZD", row["price_nzd"],
                  "• comparison NZD", row["compare_at_nzd"] or "unknown", "• available", row["listed_available"])
            if row["sku"]:
                print("  SKU", row["sku"])
            if row["online_only_tag"]:
                print("  ONLINE ONLY")
            print("  Feed timestamp", row["variant_updated_at"])
            print(" ", row["url"])
        print(info["source_url"], "retrieved", info["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
