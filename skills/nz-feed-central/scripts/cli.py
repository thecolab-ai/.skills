#!/usr/bin/env python3
"""Read Feed Central NZ prices and pickup and preorder conditions."""
import argparse
from html import unescape
import json
from pathlib import Path
import re
import sys
from urllib.parse import quote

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
        "physical stock, immediate availability or delivery. Only tags and standalone pickup/preorder labels checked. Product update "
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


def handle(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-z0-9®™-]+", value):
        raise ValueError("unexpected Feed Central handle")
    return value


def page(url, size, index):
    data = nzfetch.fetch_json(f"{url}?limit={size}&page={index}", allowed_hosts=HOSTS, timeout=15)
    rows = data["products"]
    if not isinstance(rows, list) or len(rows) > size:
        raise ValueError("unexpected product page")
    return rows


def variant(product, item):
    key, variant_id = handle(product["handle"]), item["id"]
    if (type(variant_id) is not int or variant_id <= 0 or type(product["id"]) is not int
            or product["id"] != item["product_id"] or type(item["available"]) is not bool):
        raise ValueError("invalid product, variant or availability")
    sku = item.get("sku")
    if sku is not None and not isinstance(sku, str):
        raise ValueError("unexpected SKU")
    price = item["price"]
    if not isinstance(price, str) or not re.fullmatch(r"[0-9]+\.[0-9]{2}", price):
        raise ValueError("unexpected NZD price")
    label = text(item["title"])
    return {"title": text(product["title"]), "variant": label if label != "Default Title" else None,
            "sku": (sku or "").strip() or None, "price_nzd": None if price == "0.00" else price,
            "available_online": item["available"], "updated_at": None,
            "url": f"{SITE}/products/{quote(key, safe='')}?variant={variant_id}"}


def restrictions(body):
    if not isinstance(body, str):
        raise ValueError("Missing or invalid description")
    labels = []
    for block in re.split(r"</?(?:p|br|div|li)\b[^>]*>|\n", body, flags=re.I):
        label = " ".join(unescape(re.sub(r"<[^>]*>", "", block)).split())
        if re.fullmatch(r"(?:pick[ -]?up|pre[ -]?order) only[.!]?", label, re.I):
            labels.append(label)
    return labels


def products(url):
    html = nzfetch.fetch_text(url, allowed_hosts=HOSTS, timeout=18, max_bytes=1_500_000)
    if (re.findall(r'<link rel="canonical" href="([^"]+)"', html) != [url]
            or not html.rstrip().endswith("</html>")):
        raise ValueError("Incomplete or unexpected collection page")
    count, = re.findall(r'<p class="products-count text-small">\s*(\d+) products?\s*</p>', html, re.I)
    total = int(count)
    if not 1 <= total <= 500:
        raise ValueError("Empty or oversized storefront collection")
    seen, handles, variants, results = set(), set(), set(), []
    skipped = []
    for index in range(1, (total + 49) // 50 + 1):
        batch = page(url + "/products.json", 50, index)
        if len(batch) != min(50, total - len(seen)):
            raise ValueError(f"Storefront and feed disagree, expected {total} products across all pages")
        for pos, product in enumerate(batch, (index - 1) * 50 + 1):
            if (product["id"] in seen or product["handle"] in handles
                    or not isinstance(product["variants"], list) or not 1 <= len(product["variants"]) < 100):
                raise ValueError("Duplicate product or potentially incomplete variant list")
            seen.add(product["id"])
            handles.add(product["handle"])
            try:
                tags = product["tags"]
                if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
                    raise ValueError("Missing or invalid product tags")
                pickup = next((t for t in tags if re.fullmatch(r"pick[ -]?up only", t.strip(), re.I)), None)
                preorder = next((t for t in tags if re.fullmatch(r"pre[ -]?order only", t.strip(), re.I)), None)
                notes = restrictions(product["body_html"])
            except (ValueError, KeyError, TypeError) as exc:
                skipped.append(f"product {pos}: {exc}")
                continue
            for number, item in enumerate(product["variants"], 1):
                try:
                    result = variant(product, item)
                except (ValueError, KeyError, TypeError) as exc:
                    skipped.append(f"product {pos}, variant {number}: {exc}")
                    continue
                if item["id"] in variants:
                    raise ValueError("Duplicate variant")
                variants.add(item["id"])
                results.append(dict(result, pickup_tag=pickup, preorder_tag=preorder,
                                    description_restrictions=notes))
    return results, total, skipped


def read(argv):
    meta = provenance(SITE, OWNER)
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("collection", choices=("hay-chaff", "livestock", "horse-feed"))
    parser.add_argument("--query", help="require every word in product title, option or SKU")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        terms = (args.query or "").split()
        if args.query is not None and not any(c.isalnum() for c in args.query):
            raise InvalidInput("Provide product words or a SKU")
        url = SITE + "/collections/" + args.collection
        meta = provenance(url, OWNER)
        rows, total, skipped = products(url)
        matches = []
        for row in rows:
            haystack = plain(" ".join(row[k] or "" for k in ("title", "variant")))
            sku = (row["sku"] or "").casefold()
            if all(word.casefold() in sku or all(part in haystack for part in plain(word).split())
                   for word in terms):
                matches.append(row)
        if not matches and skipped:
            raise ValueError(f"No verified match. Skipped {len(skipped)}: " + "; ".join(skipped))
        if not matches:
            raise InvalidInput("No matching variants in this collection. Stock unknown.")
        meta = provenance(url, OWNER, licence="Personal use only")
        meta.update(latest_data=None, currency="NZD", gst_included=True, terms_url=TERMS, collection_products=total,
                    total=len(rows), returned=len(matches), paging_complete=True, scope=NOTE,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    latest_data_basis="Unknown product update date")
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
        print(NOTE)
        if m["partial"]:
            print("Partial results. Skipped", m["skipped_count"], *m["skipped"])
        print(m["source_url"], "retrieved", m["retrieved_at"])
        print(TERMS)
        for r in data["results"]:
            amount = "NZD " + r["price_nzd"] if r["price_nzd"] else "price unknown"
            print(f"{r['title']} | {r['variant'] or 'standard'} | SKU {r['sku'] or 'unknown'} | {amount}")
            details = [tag for tag in (r["preorder_tag"], r["pickup_tag"]) if tag]
            notes = r["description_restrictions"]
            details.extend("Description: " + label for label in notes)
            if not r["pickup_tag"] and not any(label.lower().startswith("pick") for label in notes):
                details.append("delivery unknown")
            print(f"Online flag {r['available_online']}", *details, "update unknown", sep=" | ")
            print(r["url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
