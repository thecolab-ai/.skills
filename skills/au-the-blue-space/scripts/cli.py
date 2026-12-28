#!/usr/bin/env python3
"""Look up The Blue Space Australia prices for each product option."""
import argparse
from collections import Counter
import html
import json
import re
import sys
import unicodedata
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.thebluespace.com.au"
SITE = "https://" + HOST
HANDLE = re.compile(r"[a-z0-9][a-z0-9_-]{0,249}")
SEARCH_NOTE = "Predictive suggestions only. Total matches and further results unknown."
PRODUCT_NOTE = ("AUD including GST where applicable. Base option only, selling unit unknown. "
                "Check the listing for pack or box sizes before quoting a unit price. "
                "Shipping, checkout offers, customisation, stock and price change dates unknown.")


def normalise(text):
    """Keep fractions, inch marks and apostrophes inside product searches."""
    text = html.unescape(text).strip()
    if len(text) >= 2 and text[0] + text[-1] in ('""', "''", "“”", "‘’", "``"):
        text = text[1:-1]
    text = unicodedata.normalize("NFD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", "-", text).split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return fields


def fetch_json(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, accept="application/json,*/*", expect_json=True, **options)
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != HOST or actual.port not in (None, 443)
            or actual.path.removesuffix("/") != requested.path.removesuffix("/")
            or parse_qs(actual.query, keep_blank_values=True) != parse_qs(requested.query, keep_blank_values=True)):
        raise ValueError("Redirect changed the requested page or parameters")
    return json.loads(body.decode("utf-8"), object_pairs_hook=unique_fields)


def request(argv):
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    search = sub.add_parser("search", help="Predictive product suggestions", allow_abbrev=False)
    search.add_argument("query", help="Product name or code")
    search.add_argument("--limit", type=int, default=5, choices=range(1, 11))
    product = sub.add_parser("product", help="Check one product page", allow_abbrev=False)
    product.add_argument("handle", help="Handle returned by search")
    for command in (search, product):
        command.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "product":
        args.handle = normalise(unicodedata.normalize("NFKC", args.handle)).lower()
        if not HANDLE.fullmatch(args.handle):
            raise InputError("Use the product handle from search")
        return args, SITE + "/products/" + args.handle
    raw = args.query
    args.query = normalise(raw)
    if (not args.query.strip("\"'“”‘’` ") or max(len(raw), len(args.query)) > 160 or not args.query.isprintable()
            or any(unicodedata.category(c) == "Cc" for c in raw)):
        raise InputError("Enter 1–160 printable search characters")
    params = {"q": args.query.strip(), "resources[type]": "product", "resources[limit]": args.limit,
              "resources[options][fields]": "title,variants.sku"}
    return args, SITE + "/search/suggest.json?" + urlencode(params)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def label(item, key):
    value = item[key]
    require(isinstance(value, str) and value.strip() and "\ufffd" not in value, f"Invalid {key}")
    return value


def suggestions(data, limit):
    products = data["resources"]["results"]["products"]
    if products == [] and data != {"resources": {"results": {"products": []}}}:
        raise ValueError("Unrecognised empty suggestion response")
    require(isinstance(products, list) and len(products) <= limit, "Unexpected suggestion list")
    rows, skipped = [], []
    seen = set()
    for pos, product in enumerate(products, 1):
        name = f"suggestion {pos}"
        try:
            handle = label(product, "handle")
            require(HANDLE.fullmatch(handle), "Invalid handle")
            name = handle
            path = "/products/" + handle
            require(label(product, "url").split("?")[0] == path, "Unexpected product URL")
            require(handle not in seen, "Repeated suggestion")
            row = dict(title=label(product, "title"), handle=handle, url=SITE + path)
        except (ValueError, KeyError, TypeError):
            skipped.append(name)
            continue
        seen.add(handle)
        # Suggestions sometimes identify the matching size, without its SKU.
        matches = []
        variants = product.get("variants", [])
        if not isinstance(variants, list):
            skipped.append(handle + " options")
            variants = []
        for n, variant in enumerate(variants, 1):
            try:
                key = variant["id"]
                link = urlsplit(label(variant, "url"))
                require(type(key) is int and key > 0 and link.path == path and not link.netloc and not link.scheme
                        and parse_qs(link.query, keep_blank_values=True).get("variant") == [str(key)], "Bad variant link")
                matches.append(dict(title=label(variant, "title"), url=SITE + path + "?variant=" + str(key)))
            except (ValueError, KeyError, TypeError):
                skipped.append(f"{handle} option {n}")
        if matches:
            row["suggested_options"] = matches
        rows.append(row)
    require(rows or not products, "No verified suggestions")
    return rows, dict(total=None, complete=False, limit=limit, latest_data=None,
                      skipped=skipped, skipped_count=len(skipped), partial=bool(skipped),
                      note=SEARCH_NOTE if rows else "No suggestions listed. Product coverage unknown. " + SEARCH_NOTE)


def amount(value, cents):
    require(isinstance(value, str) and re.fullmatch(r"[0-9]+\.[0-9]{2}", value)
            and type(cents) is int and cents >= 0 and int(value.replace(".", "")) == cents,
            "Conflicting or invalid price")
    return value


def product(data, listing, handle):
    item = data["product"]
    require(item["handle"] == listing["handle"] == handle and item["id"] == listing["id"]
            and label(item, "title") == listing["title"], "Product mismatch")
    variants = item["variants"]
    ajax = listing["variants"]
    require(all(isinstance(feed, list) and 0 < len(feed) < 250 for feed in (variants, ajax)),
            "Missing or possibly capped options")
    options = item["options"]
    require(isinstance(options, list) and 1 <= len(options) <= 3, "Missing option labels")
    names = [label(o, "name") for o in options]
    require(len(names) == len(set(names)) and all(o["position"] == n for n, o in enumerate(options, 1)),
            "Ambiguous option labels")
    require(all(isinstance(o["values"], list) and o["values"] for o in options), "Missing option values")
    url = SITE + "/products/" + handle

    def verified(v, other, key):
        require(v["product_id"] == item["id"]
                and v["price_currency"] == "AUD" and v["sku"] == other["sku"], "Variant mismatch")
        values = [label(v, f"option{n}") for n in range(1, len(names)+1)]
        require(values == other["options"], "Option mismatch")
        require(all(value in option["values"] for option, value in zip(options, values)), "Unknown option")
        price = amount(v["price"], other["price"])
        compare = v["compare_at_price"]
        if compare is not None:
            require(v["compare_at_price_currency"] == "AUD", "Unexpected comparison currency")
            amount(compare, other["compare_at_price"])
        else:
            require(other["compare_at_price"] is None, "Conflicting comparison price")
        sku = v["sku"]
        require(sku is None or isinstance(sku, str), "Unexpected SKU")
        return dict(title=item["title"], sku=sku.strip() or None if sku else None,
                    options=dict(zip(names, values)), price_aud=price, compare_at_aud=compare,
                    url=url + "?variant=" + str(key))

    def identity(v):
        key = v.get("id") if isinstance(v, dict) else None
        return key if type(key) is int and key > 0 else None

    # Join by ID so one damaged or reordered record cannot shift the other pairs.
    counts = Counter(map(identity, variants))
    other_counts = Counter(map(identity, ajax))
    by_id = {identity(v): v for v in ajax}
    rows, skipped, cents = [], [], []
    primary = {identity(v): v for v in variants}
    # Report missing pairs from the longer feed, retaining product order for equal lengths.
    for pos, v in enumerate(max((variants, ajax), key=len), 1):
        key = identity(v)
        try:
            require(key and counts[key] == other_counts[key] == 1, "Missing or ambiguous variant")
            row = verified(primary[key], by_id[key], key)
        except (ValueError, KeyError, TypeError):
            sku = v.get("sku") if isinstance(v, dict) else None
            skipped.append(sku if isinstance(sku, str) and sku.strip() else
                           f"variant {key}" if key else f"position {pos}")
            continue
        cents.append(by_id[key]["price"])
        rows.append(row)
    require(rows, "No verified variants")
    low, high = listing["price_min"], listing["price_max"]
    require(type(low) is int and type(high) is int and 0 <= low <= min(cents) <= max(cents) <= high,
            "Price range mismatch")
    if not skipped:
        for option in options:
            require(set(option["values"]) == {r["options"][option["name"]] for r in rows}, "Missing option values")
        require(min(cents) == low and max(cents) == high, "Price range mismatch")
    return rows, dict(total=max(len(variants), len(ajax)), complete=not skipped, latest_data=None, note=PRODUCT_NOTE,
                      skipped=skipped, skipped_count=len(skipped), partial=bool(skipped),
                      cross_check_url=url + ".js")


def render(doc):
    meta = doc["meta"]
    print(f"The Blue Space • {meta['retrieved_at']} • {meta['source_url']}")
    print(f"{meta['returned']} returned • {meta['note']}")
    if meta["skipped_count"]:
        print("Partial. Skipped", meta["skipped_count"], *meta["skipped"], sep=" • ")
    for row in doc["results"]:
        print(row["title"], row["url"], sep=" • ")
        if "handle" in row:
            print("  " + row["handle"])
            for option in row.get("suggested_options", []):
                print("  Suggested option", option["title"], option["url"])
        else:
            print("  " + " • ".join(f"{k}: {v}" for k, v in row["options"].items()))
            print("  SKU", row["sku"] or "unknown", "• AUD", row["price_aud"])
            if row["compare_at_aud"]:
                print("  Compare at AUD", row["compare_at_aud"])


def main(argv):
    url = SITE
    retry = None

    def metadata():
        return provenance(url, "The Blue Space")

    try:
        args, url = request(argv)
        options = dict(timeout=10, allowed_hosts={HOST}, max_bytes=6_000_000)
        if args.command == "search":
            rows, info = suggestions(fetch_json(url, **options), args.limit)
        else:
            url += ".json"
            data = fetch_json(url, **options)
            url = url.removesuffix(".json") + ".js"
            listing = fetch_json(url, **options)
            url = url.removesuffix(".js") + ".json"
            rows, info = product(data, listing, args.handle)
        doc = result_envelope(rows, dict(metadata(), **info, returned=len(rows)))
        code = 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        retry = exc.retry_after
        if isinstance(exc, nzfetch.Blocked):
            code, message = 4, f"network error: blocked: {exc}"
        elif exc.status == 404 and args.command == "product" and not exc.limited:
            code, message = 2, "Product handle not found (HTTP 404)"
        elif isinstance(exc, (nzfetch.UnexpectedReply, nzfetch.ResponseTooLarge)):
            code, message = 6, f"Invalid reply: {exc}"
        else:
            code, message = 5, f"network error: {exc}"
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError) as exc:
        code, message = 6, f"Unexpected The Blue Space response: {exc}"
    if code:
        doc = error_envelope(code, message, metadata(), retry_after=retry)
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif code:
        print(f"Error: {message} ({url})", file=sys.stderr)
    else:
        render(doc)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
