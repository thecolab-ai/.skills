#!/usr/bin/env python3
"""Read NZ prices and online availability flags from Chook Manor collections."""
import argparse
import html
from decimal import Decimal
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qsl, urlsplit, quote

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

SHOP = "https://chookmanor.co.nz"
OWNER = "Chook Manor Ltd"
COLLECTIONS = {"feed": "food", "feeders-drinkers": "drinkers-feeders",
               "bedding": "bedding-1", "nesting": "nesting", "doors": "coop-door-openers"}
OPTIONS = dict(allowed_hosts={"chookmanor.co.nz"}, timeout=15, max_bytes=4_000_000)
PAGE_SIZE = 100
NOTE = ("NZD per listed option. Online flags may include preorder items. Keep title restrictions. "
        "Physical stock and shipping unknown. Product update dates unknown.")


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


def same_request(url, final):
    # Query order, equivalent escaping and a closing slash can change on redirect.
    def parts(value):
        u = urlsplit(value)
        return (u.scheme, u.netloc.lower(), u.path.removesuffix("/"),
                sorted(parse_qsl(u.query, keep_blank_values=True, errors="strict")))

    return parts(url) == parts(final)


def fetch(url, *, feed=False, **kwargs):
    body, _, final = nzfetch.fetch_bytes(url, accept="application/json,*/*" if feed else "*/*", **kwargs)
    if not same_request(url, final):
        raise ValueError("Store redirect changed the catalogue or page")
    return json.loads(body) if feed else body.decode("utf-8")


def catalogue(url):
    html = re.sub(r"<!--.*?-->", "", fetch(url, **OPTIONS), flags=re.S)
    if (re.findall(r'<link rel="canonical" href="([^"]+)"', html) != [url]
            or not html.rstrip().endswith("</html>")
            or re.findall(r'Shopify.currency = \{"active":"([^"]+)"', html) != ["NZD"]):
        raise ValueError("Unexpected collection, currency or incomplete HTML")
    counts = re.findall(r'<p id="CollectionProductCount"[^>]*>\s*(\d+) products?\s*</p>', html)
    if len(counts) != 1 or not 0 <= int(counts[0]) <= 1000:
        raise ValueError("Missing or unsupported collection count")
    total = int(counts[0])
    if not total:
        visible = re.sub(r"<(script|style)\b[^>]*>.*?</\1>", "", html, flags=re.I | re.S)
        if re.search(r"""\brel\s*=\s*['"]?next\b|[?&]page=|/products/|data-product-id|"""
                     r"unavailable|unable to load|failed to load|maintenance|access denied", visible, re.I):
            raise ValueError("Conflicting empty storefront")
    products = []
    for offset in range(0, max(1, total), PAGE_SIZE):
        endpoint = f"{url}/products.json?limit={PAGE_SIZE}&page={offset // PAGE_SIZE + 1}"
        reply = fetch(endpoint, feed=True, **OPTIONS)
        if not isinstance(reply, dict) or set(reply) != {"products"}:
            raise ValueError("Unexpected product feed or continuation")
        batch = reply["products"]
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


PRICE = re.compile(r"(?:0|[1-9][0-9]*)\.[0-9]{2}")
SIZE = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)[\s\u2010-\u2015\u2212-]*(kg|g|mls?|l(?:tr|itre)?s?)\b")


def sizes(text):
    return {(n, "l" if unit.startswith("l") else unit.removesuffix("s")) for n, unit in SIZE.findall(text)}


def matches(row, query, description=()):
    text = plain(row["title"] + " " + (row["option"] or ""))
    sku = plain(row["sku"])
    if sku and plain(query) == sku:
        return True
    # A code like MDF-400G identifies a 400 ml drinker. Match SKU tokens
    # before interpreting their digits as pack sizes.
    def sku_code(token):
        code = plain(token)
        return code == sku or (" " in code and code in sku)

    remaining = " ".join(token for token in query.split() if not (SIZE.search(token) and sku_code(token)))
    requested = sizes(remaining)
    if requested:
        # A copied title can list several packs. Only keep options among
        # those requested, and require every size to occur on the product.
        options = sizes(plain(row["option"]))
        if not requested <= sizes(text) or (options and not options & requested):
            return False
    words = [plain(token) for token in SIZE.sub(" ", remaining).split()]
    return all(word in sku or all(part in text or (part.isalpha() and part in description)
                                  for part in word.split()) for word in words)


def option(product, item):
    if identifier(item["product_id"]) != product["id"] or type(item["available"]) is not bool:
        raise ValueError("invalid product link or availability")
    amount = item["price"]
    if not isinstance(amount, str) or not PRICE.fullmatch(amount):
        raise ValueError("invalid price")
    compare = item.get("compare_at_price")
    if not (isinstance(compare, str) and PRICE.fullmatch(compare) and Decimal(compare) > Decimal(amount) > 0):
        compare = None
    sku = item.get("sku")
    if sku is not None and not isinstance(sku, str):
        raise ValueError("invalid SKU")
    name = label(item["title"])
    return dict(title=label(product["title"]), option=None if name == "Default Title" else name,
                sku=(sku or "").strip() or None, price_nzd=None if amount == "0.00" else amount,
                available_online=item["available"], compare_at_price_nzd=compare,
                updated_at=None,
                url=f"{SHOP}/products/{quote(product['handle'], safe='')}?variant={item['id']}")


def parse(products, descriptions=None):
    rows, skipped = [], []
    ids, handles, variants = set(), set(), set()
    for pos, product in enumerate(products, 1):
        where = f"product {pos}"
        if isinstance(product, dict) and isinstance(product.get("title"), str):
            where += " " + product["title"][:100]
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
        body = product.get("body_html")
        description = None
        if descriptions is not None and isinstance(body, str):
            description = set(re.findall(r"\w+", plain(re.sub(r"<[^>]*>", " ", body))))
        for index, item in enumerate(items, 1):
            try:
                vid = identifier(item["id"])
                row = option(product, item)
            except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
                name = item.get("title") if isinstance(item, dict) else None
                label_text = f" ({name})" if isinstance(name, str) else ""
                skipped.append(f"{where}, option {index}{label_text}: {exc}")
                continue
            if vid in variants:
                raise ValueError("Repeated variant ID")
            variants.add(vid)
            rows.append(row)
            if description:
                descriptions[row["url"]] = description
    if products and not rows:
        raise ValueError("No verifiable options. " + "; ".join(skipped[:3]))
    return rows, skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("collection", type=lambda value: plain(value).replace(" ", "-"), choices=COLLECTIONS)
    parser.add_argument("--query", help="match product, option or SKU, then try description text")
    parser.add_argument("--json", action="store_true")
    url = SHOP
    try:
        args = parser.parse_args(argv)
        if args.query is not None and not any(c.isalnum() for c in plain(args.query)):
            raise Invalid("Enter a product, option or SKU")
        query = (args.query or "").casefold()
        url += "/collections/" + COLLECTIONS[args.collection]
        products = catalogue(url)
        descriptions = {}
        rows, skipped = parse(products, descriptions if query else None)
        results = [row for row in rows if matches(row, query)]
        fallback = bool(products and not results and query)
        if fallback:
            results = [row for row in rows if matches(row, query, descriptions.get(row["url"], ()))]
        if products and not results:
            if skipped:
                raise ValueError("No verified match in partial feed. " + "; ".join(skipped[:3]))
            raise Invalid("No matching options in this collection. Stock unknown.")
        meta = provenance(url, OWNER)
        meta.update(latest_data=None, currency="NZD", collection_products=len(products), verified_options=len(rows),
                    returned=len(results), paging_complete=True, partial=bool(skipped),
                    skipped_count=len(skipped), skipped=skipped, warning=NOTE)
        if not products:
            meta["warning"] = "No products listed in this collection. Stock unknown. " + NOTE
        meta["description_match"] = fallback
        if fallback:
            meta["warning"] += " Matched description text. It can mention other products."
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
        print(m["warning"])
        if m["partial"]:
            print("Partial results. Skipped", m["skipped_count"], *m["skipped"], sep="\n")
        for r in data["results"]:
            comparison = ["compare at NZD " + r["compare_at_price_nzd"]] if r["compare_at_price_nzd"] else []
            print(r["title"], r["option"] or "standard", r["sku"] or "SKU unknown",
                  "NZD " + r["price_nzd"] if r["price_nzd"] else "price unknown",
                  *comparison,
                  f"online flag {r['available_online']}", "update unknown", r["url"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
