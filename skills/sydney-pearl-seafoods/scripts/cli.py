#!/usr/bin/env python3
"""Find pack prices by product title in Pearl Seafoods' Sydney retail feed."""
import unicodedata
import html
import argparse
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch

HOST = "pearlseafoods.au"
ROOT = "https://" + HOST
LIMIT = 250
URL = f"{ROOT}/products.json?limit={LIMIT}"
OWNER = "Pearl Seafoods Pty Ltd"
WARNING = ("Public feed only. Price dates and freshness unknown. Available is the online listing flag. "
           "Stock, order cutoffs and delivery or pickup availability are unknown.")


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


def label(value):
    if not isinstance(value, str) or not value.strip() or not value.isprintable() or "\ufffd" in value:
        raise ValueError("Invalid product or pack label")
    return value.strip()


def parse(data, query):
    products = data["products"]
    # The feed has no count, so an empty one cannot be told from a failed one.
    if set(data) != {"products"} or not isinstance(products, list) or not 0 < len(products) < LIMIT:
        raise ValueError("Empty, potentially paginated or changed feed")
    product_ids, variant_ids, handles = set(), set(), set()
    rows = []
    for product in products:
        pid, handle = product["id"], product["handle"]
        title = label(product["title"])
        packs = product["variants"]
        if (type(pid) is not int or pid <= 0 or pid in product_ids
                or not re.fullmatch("[a-z0-9-]+", handle) or handle in handles
                or not isinstance(packs, list) or not 0 < len(packs) < 100):
            raise ValueError("Missing or repeated product, or incomplete variant list")
        handles.add(handle)
        product_ids.add(pid)
        for pack in packs:
            vid, amount, available = pack["id"], pack["price"], pack["available"]
            size = label(pack["title"])
            if (type(vid) is not int or vid <= 0 or vid in variant_ids or pack["product_id"] != pid
                    or size == "Default Title" or type(available) is not bool
                    or not re.fullmatch(r"[0-9]+\.[0-9]{2}", amount) or amount == "0.00"):
                raise ValueError("Invalid variant, pack price or availability flag")
            variant_ids.add(vid)
            if query in plain(title):
                rows.append(dict(product=title, pack=size, price_aud=amount, listed_available=available,
                                 variant_updated_at=None, url=f"{ROOT}/products/{handle}?variant={vid}"))
    if not rows:
        raise Invalid("No matching product title in the public feed")
    return rows, len(products), len(variant_ids)


def request(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("query", help="part of a product title, case insensitive")
    parser.add_argument("--json", action="store_true")
    try:
        query = plain(parser.parse_args(argv).query)
        if not query:
            raise Invalid("Enter part of a product title")
        data = empty_page.no_error(nzfetch.fetch_json(URL, allowed_hosts={HOST}, max_bytes=2000000, timeout=12, same_page=True))
        rows, products, total = parse(data, query)
        meta = provenance(URL, OWNER, licence="All rights reserved. " + ROOT + "/policies/terms-of-service")
        meta.update(products_in_feed=products, total_variants=total, returned=len(rows), paging_complete=True,
                    price_date=None, currency="AUD", warning=WARNING)
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(URL, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Cannot verify seafood listings: {exc}", provenance(URL, OWNER))


def main(argv):
    data = request(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(OWNER, URL, "retrieved", meta["retrieved_at"])
        print(meta["returned"], "of", meta["total_variants"], "variants.", meta["warning"])
        for row in data["results"]:
            print(row["product"], row["pack"], "AUD " + row["price_aud"],
                  "available flag " + str(row["listed_available"]),
                  row["url"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
