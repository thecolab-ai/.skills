#!/usr/bin/env python3
"""Read NZ prices and online availability flags from Chook Manor collections."""
import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys
from urllib.parse import quote

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import html
import unicodedata
import nzfetch

SHOP = "https://chookmanor.co.nz"
OWNER = "Chook Manor Ltd"
COLLECTIONS = {"feed": "food", "feeders-drinkers": "drinkers-feeders",
               "bedding": "bedding-1", "nesting": "nesting", "doors": "coop-door-openers"}
OPTIONS = dict(allowed_hosts={"chookmanor.co.nz"}, timeout=15, max_bytes=4_000_000)
PAGE_SIZE = 100
NOTE = ("NZD per listed option. Online flags may include preorder items. Keep title restrictions. "
        "Physical stock and shipping unknown. Update times describe feed entries, not price changes.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def catalogue(url):
    html = nzfetch.fetch_text(url, **OPTIONS)
    if (re.findall(r'<link rel="canonical" href="([^"]+)"', html) != [url]
            or not html.rstrip().endswith("</html>")
            or re.findall(r'Shopify.currency = \{"active":"([^"]+)"', html) != ["NZD"]):
        raise ValueError("Unexpected collection, currency or incomplete HTML")
    counts = re.findall(r'<p id="CollectionProductCount"[^>]*>\s*(\d+) products?\s*</p>', html)
    if len(counts) != 1 or not 1 <= int(counts[0]) <= 1000:
        raise ValueError("Missing or unsupported collection count")
    total = int(counts[0])
    products = []
    for offset in range(0, total, PAGE_SIZE):
        endpoint = f"{url}/products.json?limit={PAGE_SIZE}&page={offset // PAGE_SIZE + 1}"
        batch = nzfetch.fetch_json(endpoint, **OPTIONS)["products"]
        if not isinstance(batch, list) or len(batch) != min(PAGE_SIZE, total - offset):
            raise ValueError(f"Feed and storefront disagree on coverage of {total} products")
        products.extend(batch)
    return products


def label(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("missing label")
    return " ".join(value.split())


def identifier(value):
    if type(value) is not int or value <= 0:
        raise ValueError("invalid ID")
    return value


def option(product, item, now):
    if identifier(item["product_id"]) != product["id"] or type(item["available"]) is not bool:
        raise ValueError("invalid product link or availability")
    stamp = datetime.fromisoformat(item["updated_at"].replace("Z", "+00:00"))
    if stamp.tzinfo is None or not now - timedelta(days=2) <= stamp <= now + timedelta(minutes=5):
        raise ValueError("stale or invalid feed timestamp")
    amount = item["price"]
    if not isinstance(amount, str) or not re.fullmatch(r"(?:0|[1-9][0-9]*)\.[0-9]{2}", amount):
        raise ValueError("invalid price")
    sku = item.get("sku")
    if sku is not None and not isinstance(sku, str):
        raise ValueError("invalid SKU")
    name = label(item["title"])
    return dict(title=label(product["title"]), option=None if name == "Default Title" else name,
                sku=(sku or "").strip() or None, price_nzd=None if amount == "0.00" else amount,
                available_online=item["available"],
                updated_at=stamp.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
                url=f"{SHOP}/products/{quote(product['handle'], safe='')}?variant={item['id']}")


def parse(products, now):
    rows, skipped = [], []
    ids, handles, variants = set(), set(), set()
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
        for index, item in enumerate(items, 1):
            try:
                vid = identifier(item["id"])
                row = option(product, item, now)
            except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
                skipped.append(f"{where}, option {index}: {exc}")
                continue
            if vid in variants:
                raise ValueError("Repeated variant ID")
            variants.add(vid)
            rows.append(row)
    if not rows:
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
        words = plain(args.query).split()
        url += "/collections/" + COLLECTIONS[args.collection]
        products = catalogue(url)
        rows, skipped = parse(products, datetime.now(timezone.utc))
        results = []
        for row in rows:
            text = plain(" ".join(row[key] or "" for key in ("title", "option", "sku")))
            if all(word in text for word in words):
                results.append(row)
        if not results:
            if skipped:
                raise ValueError("No verified match in partial feed. " + "; ".join(skipped[:3]))
            raise Invalid("No matching options in this collection. Stock unknown.")
        meta = provenance(url, OWNER, latest_data=max(r["updated_at"] for r in results))
        meta.update(currency="NZD", collection_products=len(products), verified_options=len(rows),
                    returned=len(results), paging_complete=True, partial=bool(skipped),
                    skipped_count=len(skipped), skipped=skipped, warning=NOTE)
        return result_envelope(results, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.UnexpectedReply:
        return error_envelope(6, "Invalid product feed", provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"network error: {exc}", provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError) as exc:
        return error_envelope(6, f"Cannot verify Chook Manor data: {exc}", provenance(url, OWNER))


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
        print(NOTE)
        if m["partial"]:
            print("Partial results. Skipped", m["skipped_count"], *m["skipped"], sep="\n")
        for r in data["results"]:
            print(r["title"], r["option"] or "standard", r["sku"] or "SKU unknown",
                  "NZD " + r["price_nzd"] if r["price_nzd"] else "price unknown",
                  f"online flag {r['available_online']}", r["updated_at"], r["url"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
