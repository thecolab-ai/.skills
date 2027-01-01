#!/usr/bin/env python3
"""Read NZ prices and online availability flags from Bear & Moo collections."""
import html
import unicodedata
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import json
from html import unescape
from pathlib import Path
import re
import sys
from urllib.parse import parse_qsl, quote, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

SHOP = "https://bearandmoo.co.nz"
OWNER = "Bear and Moo Limited"
COLLECTIONS = {"nappies": "cloth-nappies", "swim": "swim-nappies",
               "newborn": "newborn-nappies", "inserts": "inserts",
               "packs": "value-packs-cloth-nappies"}
OPTIONS = dict(allowed_hosts={"bearandmoo.co.nz"}, timeout=15, max_bytes=4_000_000)
PAGE_SIZE = 100
NOTE = ("NZD per option or bundle. Online flags do not confirm individual bundle choices, "
        "physical stock or shipping. Product and price update times unknown.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def sku_key(value):
    # Keep separators, even at the edge of a fragment such as "CH786-".
    return "-".join(plain(part) for part in re.split(r"[-\u2010-\u2015\u2212]", value or ""))


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def request_key(url):
    parts = urlsplit(url)
    return (parts.scheme, parts.netloc.lower(), parts.path.rstrip("/"),
            sorted(parse_qsl(parts.query, keep_blank_values=True, errors="strict")))


def fetch(url, *, feed=False):
    body, _, final = nzfetch.fetch_bytes(url, **OPTIONS, expect_json=feed,
                                         accept="application/json,*/*" if feed else "*/*")
    if request_key(final) != request_key(url):
        raise ValueError("Redirect changed collection, market or page")
    return body.decode("utf-8")


def catalogue(url):
    base = url.removesuffix("?country=NZ")
    html = re.sub(r"<!--.*?-->", "", fetch(url), flags=re.S)
    if (re.findall(r'<link rel="canonical" href="([^"]+)"', html) != [base]
            or not html.rstrip().endswith("</html>")
            or re.findall(r'Shopify.currency = \{"active":"([^"]+)"', html) != ["NZD"]):
        raise ValueError("Unexpected collection, currency or incomplete HTML")
    # Shopify's collection metadata also counts items outside the NZ listing.
    brands = {}
    for block in re.findall(r'<label[^>]*>.*?</label>', html, re.S):
        if 'name="filter.p.vendor"' not in block:
            continue
        name = re.search(r'value="([^"]+)"', block)
        count = re.search(r"filter-products-count'>\((\d+)\)</span>", block)
        if not name or not count or unescape(name[1]) in brands:
            raise ValueError("Invalid brand count")
        brands[unescape(name[1])] = int(count[1])
    total = sum(brands.values())
    if not brands or total > 1000 or html.count('name="filter.p.vendor"') != len(brands):
        raise ValueError("Missing or unsupported collection count")
    products = []
    if not total:
        visible = re.sub(r"<(script|style)\b[^>]*>.*?</\1>", "", html, flags=re.I | re.S)
        if re.search(r"""\brel\s*=\s*['"]?next\b|[?&]page=|/products/|data-product-id|"""
                     r"unavailable|unable to load|failed to load|maintenance|access denied", visible, re.I):
            raise ValueError("Conflicting empty storefront")
    for offset in range(0, max(1, total), PAGE_SIZE):
        endpoint = f"{base}/products.json?country=NZ&limit={PAGE_SIZE}&page={offset // PAGE_SIZE + 1}"
        page = json.loads(fetch(endpoint, feed=True))
        if not isinstance(page, dict) or set(page) != {"products"}:
            raise ValueError("Unexpected product feed or pagination")
        batch = page["products"]
        if not isinstance(batch, list) or len(batch) != min(PAGE_SIZE, total - offset):
            raise ValueError(f"Feed and storefront disagree on coverage of {total} products")
        products.extend(batch)
    for item in products:
        if isinstance(item, dict) and isinstance(item.get("vendor"), str):
            brand = item["vendor"]
            if brand not in brands:
                continue  # Report this product separately in parse.
            if brands[brand] <= 0:
                raise ValueError("NZ brand totals disagree with feed")
            brands[brand] -= 1
    return products, brands.keys()


def label(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("missing label")
    return " ".join(value.split())


def identifier(value):
    if type(value) is not int or value <= 0:
        raise ValueError("invalid ID")
    return value


PRICE = re.compile(r"(?:0|[1-9][0-9]*)\.[0-9]{2}")


def option(product, item, now):
    if identifier(item["product_id"]) != product["id"] or type(item["available"]) is not bool:
        raise ValueError("invalid product link or availability")
    stamp = datetime.fromisoformat(item["updated_at"].replace("Z", "+00:00"))
    if stamp.tzinfo is None or stamp > now + timedelta(minutes=5):
        raise ValueError("invalid feed timestamp")
    amount = item["price"]
    if not isinstance(amount, str) or not PRICE.fullmatch(amount):
        raise ValueError("invalid price")
    compare = item.get("compare_at_price")
    if not isinstance(compare, str) or not PRICE.fullmatch(compare) or compare == "0.00":
        compare = None
    sku = item.get("sku")
    if sku is not None and not isinstance(sku, str):
        raise ValueError("invalid SKU")
    name = label(item["title"])
    return dict(title=label(product["title"]), vendor=label(product["vendor"]),
                option=None if name == "Default Title" else name,
                sku=(sku or "").strip() or None, price_nzd=None if amount == "0.00" else amount,
                compare_at_price_nzd=compare, available_online=item["available"],
                updated_at=None, feed_old=now - stamp > timedelta(days=2),
                url=f"{SHOP}/products/{quote(product['handle'], safe='')}?country=NZ&variant={item['id']}")


def parse(products, now, brands=None):
    rows, skipped = [], []
    ids, handles = set(), set()
    # Withhold every use of a shared variant link, including the first one.
    variants = Counter(
        item["id"] for product in products
        if isinstance(product, dict) and isinstance(product.get("variants"), list)
        for item in product["variants"]
        if isinstance(item, dict) and type(item.get("id")) is int
    )
    for pos, product in enumerate(products, 1):
        where = f"product {pos}"
        try:
            pid = identifier(product["id"])
            where += f" (ID {pid})"
            handle = product["handle"]
            if not isinstance(handle, str) or not re.fullmatch(r"[a-z0-9-]+", handle):
                raise ValueError("invalid product handle")
            items = product["variants"]
            if not isinstance(items, list) or not 1 <= len(items) < 100:
                raise ValueError("empty or potentially capped variant list")
        except (ValueError, KeyError, TypeError) as exc:
            skipped.append(f"{where}: {exc}")
            continue
        if pid in ids or handle in handles:
            raise ValueError("Repeated product in paged feed")
        ids.add(pid)
        handles.add(handle)
        if brands is not None and (not isinstance(product.get("vendor"), str) or product["vendor"] not in brands):
            skipped.append(f"{where}: missing or unlisted vendor")
            continue
        options = product.get("options")
        if isinstance(options, list) and len(options) == 1 and isinstance(options[0], dict):
            values = options[0].get("values")
            if isinstance(values, list) and len(values) != len(items):
                skipped.append(f"{where}: variant count differs from option list")
                continue
        for index, item in enumerate(items, 1):
            try:
                vid = identifier(item["id"])
                if variants[vid] > 1:
                    raise ValueError(f"repeated variant ID {vid}")
                row = option(product, item, now)
            except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
                skipped.append(f"{where}, option {index}: {exc}")
                continue
            rows.append(row)
    if products and not rows:
        raise ValueError("No verifiable options. " + "; ".join(skipped[:3]))
    return rows, skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("collection", choices=COLLECTIONS)
    parser.add_argument("--query", help="match all words in product, option or SKU")
    parser.add_argument("--json", action="store_true")
    url = SHOP
    try:
        args = parser.parse_args(argv)
        if args.query is not None and not any(c.isalnum() for c in args.query):
            raise Invalid("Enter a product, option or SKU")
        # Keep SKU fragments together so the B in CH786-B cannot match BMO.
        query = re.sub(r"(?<=\d)\s*[-\u2010-\u2015\u2212]\s*(?=[BS]\b)", "-", args.query or "", flags=re.I)
        words = [(sku_key(word), plain(word).split()) for word in query.split()]
        url += "/collections/" + COLLECTIONS[args.collection] + "?country=NZ"
        products, brands = catalogue(url)
        rows, skipped = parse(products, datetime.now(timezone.utc), brands)
        results = []
        for row in rows:
            text = plain(" ".join(row[key] or "" for key in ("title", "option")))
            sku = sku_key(row["sku"])
            if all(fragment in sku or all(part in text for part in parts) for fragment, parts in words):
                results.append(row)
        if products and not results:
            if skipped:
                raise ValueError("No verified match in partial feed. " + "; ".join(skipped[:3]))
            raise Invalid("No matching options in this collection. Stock unknown.")
        warning = NOTE if products else "No products listed in this collection. Stock unknown. " + NOTE
        old = sum(r.pop("feed_old") for r in results)
        if old:
            warning = f"Feed timestamps over two days old for {old} options. " + warning
        meta = provenance(url, OWNER)
        meta.update(latest_data=None, currency="NZD", collection_products=len(products), verified_options=len(rows),
                    returned=len(results), paging_complete=True, partial=bool(skipped),
                    skipped_count=len(skipped), skipped=skipped, warning=warning)
        return result_envelope(results, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.UnexpectedReply:
        return error_envelope(6, "Invalid product feed", provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"network error: {exc}", provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError) as exc:
        return error_envelope(6, f"Cannot verify Bear & Moo data: {exc}", provenance(url, OWNER))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        print(OWNER, m["source_url"], "retrieved", m["retrieved_at"])
        print(f"{m['returned']} of {m['verified_options']} verified options, "
              f"{m['collection_products']} products, all pages")
        print(m["warning"])
        if m["partial"]:
            print("Partial results. Skipped", m["skipped_count"], *m["skipped"], sep="\n")
        for r in data["results"]:
            price = "NZD " + r["price_nzd"] if r["price_nzd"] else "price unknown"
            if r["compare_at_price_nzd"]:
                price += " (compare at NZD " + r["compare_at_price_nzd"] + ")"
            print(r["title"], r["vendor"], r["option"] or "standard", r["sku"] or "SKU unknown", price,
                  f"online flag {r['available_online']}", r["url"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
