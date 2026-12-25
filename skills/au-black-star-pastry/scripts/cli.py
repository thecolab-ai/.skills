#!/usr/bin/env python3
"""Read a Black Star Pastry Australia collection, with prices per size or box option."""
import html
import unicodedata
import argparse
from collections import Counter
from datetime import datetime, timezone, timedelta
import json
from pathlib import Path
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "blackstarpastry.com"
ROOT = "https://" + HOST
COLLECTIONS = ("cakes", "pastries", "tier-cakes", "catering-boxes", "celebration-cakes")
NOTE = ("AUD per listed option. Online flags do not confirm store stock, order capacity, pickup "
        "or delivery. Feed timestamps can be request times. Product and price dates unknown.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def require(ok, message):
    if not ok:
        raise ValueError(message)


def label(value):
    require(isinstance(value, str) and value.strip() and "\ufffd" not in value, "Invalid label")
    return " ".join(value.split())


def collection_total(page, url):
    require("</html>" in page and re.findall(r'<link rel="canonical" href="([^"]+)"', page) == [url],
            "Cannot verify collection page")
    require(re.findall(r'Shopify.country = "([^"]+)"', page) == ["AU"] and
            re.findall(r'Shopify.currency = \{"active":"([^"]+)"', page) == ["AUD"],
            "Australian dollar storefront not confirmed")
    if "No products found" in re.findall(r'<span id="ProductCountDesktop">([^<]*)</span>', page):
        empty_page.check(page, region="#product-grid", notice="No products found")
        return 0
    empty_page.loaded(page)
    counts = re.findall(r'<span id="ProductCountDesktop">Showing (\d+) of (\d+) Products?</span>', page)
    require(len(counts) == 1, "Missing or ambiguous collection size")
    shown, total = map(int, counts[0])
    require(0 < shown <= total <= 250, "Additional feed pages required")
    return total


def key(item, field):
    value = item.get(field) if isinstance(item, dict) else None
    return value if type(value) is int and value > 0 else None


def offer(product, variant, options, now):
    require(key(variant, "product_id") == product["id"], "Wrong product")
    parts = [label(variant[f"option{i}"]) for i in range(1, len(options) + 1)]
    require(all(v in option["values"] for v, option in zip(parts, options))
            and variant["title"] == " / ".join(parts), "Unverified option")
    price = variant["price"]
    require(isinstance(price, str) and re.fullmatch(r"[0-9]+\.[0-9]{2}", price) and float(price) > 0,
            "Unverified price")
    require(type(variant["available"]) is bool, "Unknown availability")
    stamp = variant.get("updated_at")
    try:
        updated = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        if not updated.tzinfo or updated > now + timedelta(minutes=5):
            stamp = None
    except (AttributeError, TypeError, ValueError):
        stamp = None
    return dict(product=label(product["title"]), option=label(variant["title"]),
                option_fields=[label(o["name"]) for o in options], price_aud=price,
                available=variant["available"], updated_at=stamp, variant_id=variant["id"],
                url=f'{ROOT}/products/{product["handle"]}?variant={variant["id"]}')


def parse(data, total, now):
    require(set(data) == {"products"}, "Changed collection feed")
    products = data["products"]
    require(isinstance(products, list) and len(products) == total, "Feed and collection counts disagree")
    ids = Counter(key(p, "id") for p in products)
    handles = Counter(p["handle"] for p in products if isinstance(p, dict) and isinstance(p.get("handle"), str))
    variants = Counter(key(v, "id") for p in products if isinstance(p, dict)
                       and isinstance(p.get("variants"), list) for v in p["variants"])
    rows, skipped = [], []
    for pos, product in enumerate(products, 1):
        ref = dict(product_position=pos, product_id=key(product, "id"))
        try:
            require(ref["product_id"] and ids[product["id"]] == 1, "Missing or duplicate product ID")
            handle = product["handle"]
            require(re.fullmatch("[a-z0-9-]+", handle) and handles[handle] == 1, "Invalid product link")
            ref["product"] = label(product["title"])
            choices, options = product["variants"], product["options"]
            require(isinstance(choices, list) and choices and isinstance(options, list) and 1 <= len(options) <= 3,
                    "Missing variants or options")
            for n, opt in enumerate(options, 1):
                require(opt["position"] == n and isinstance(opt["values"], list) and opt["values"]
                        and all(isinstance(v, str) and v.strip() for v in opt["values"]),
                        "Changed option structure")
                observed = {v.get(f"option{n}") for v in choices if isinstance(v, dict)
                            and isinstance(v.get(f"option{n}"), str)}
                if set(opt["values"]) - observed:
                    skipped.append(dict(ref, missing_options=sorted(set(opt["values"]) - observed)))
        except (KeyError, TypeError, ValueError, AttributeError):
            skipped.append(ref)
            continue
        for num, variant in enumerate(choices, 1):
            ident = key(variant, "id")
            try:
                require(ident and variants[ident] == 1, "Missing or duplicate variant ID")
                rows.append(offer(product, variant, options, now))
            except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
                skipped.append(dict(ref, variant_position=num, variant_id=ident))
    require(rows or not total, "No verified product options")
    return rows, skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("collection", choices=COLLECTIONS)
    parser.add_argument("--search", help="Substring of the product or option")
    parser.add_argument("--json", action="store_true")
    url = ROOT + "/collections/cakes"
    try:
        args = parser.parse_args(argv)
        term = plain(args.search)
        if args.search is not None and not term:
            raise Invalid("Enter a product or option")
        url = ROOT + "/collections/" + args.collection
        page = nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=15, max_bytes=4_000_000, same_page=True)
        total = collection_total(page, url)
        feed = url + "/products.json?limit=250&page=1"
        data = empty_page.no_error(nzfetch.fetch_json(feed, allowed_hosts={HOST}, timeout=15, max_bytes=6_000_000, same_page=True))
        rows, skipped = parse(data, total, datetime.now(timezone.utc))
        results = [r for r in rows if any(term in plain(r[k]) for k in ("product", "option"))]
        meta = provenance(url, "Black Star Pastry", licence="Black Star Pastry website terms restrict reuse")
        meta.update(latest_data=None, feed_url=feed, total_products=total, verified_variants=len(rows), returned=len(results),
                    paging_complete=True, partial=bool(skipped), skipped=skipped, skipped_count=len(skipped), note=NOTE)
        if not total:
            meta["note"] += " No products listed. Availability is unknown."
        elif not results:
            if skipped:
                return error_envelope(6, "No verified match in partial collection", meta)
            return error_envelope(2, "No matching option in this collection", meta)
        return result_envelope(results, meta)
    except (ValueError, KeyError, TypeError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, (nzfetch.UnexpectedReply, nzfetch.ResponseTooLarge)):
            code = 5
        prefix = "network error: " if code in (4, 5) else "Cannot verify collection: " if code == 6 else ""
        return error_envelope(code, prefix + str(exc), provenance(url, "Black Star Pastry"),
                              retry_after=getattr(exc, "retry_after", None))


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(doc["error"]["message"], m["source_url"], file=sys.stderr)
    else:
        print(m["source_url"], "retrieved", m["retrieved_at"], m["note"])
        print(m["returned"], "of", m["verified_variants"], "verified variants across", m["total_products"],
              "listed products. Collection paging complete.")
        if m["partial"]:
            print("Partial. Skipped or incomplete", m["skipped_count"], m["skipped"])
        for r in doc["results"]:
            print(r["product"], " / ".join(r["option_fields"]), r["option"], "AUD " + r["price_aud"],
                  "available" if r["available"] else "unavailable", "feed timestamp " + (r["updated_at"] or "unknown"), r["url"], sep=" | ")
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
