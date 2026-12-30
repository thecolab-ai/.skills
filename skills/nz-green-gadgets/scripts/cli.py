#!/usr/bin/env python3
"""Read Green Gadgets NZ product suggestions and individual product variants."""
import argparse
from collections import Counter
import html
import json
import unicodedata
from pathlib import Path
import re
import sys
from urllib.parse import parse_qs, urlencode, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import provenance, result_envelope, error_envelope

HOST = "shop.greengadgets.co.nz"
BASE = "https://" + HOST
PRODUCT = BASE + "/products/"
HANDLE = re.compile(r"[a-z0-9][a-z0-9_-]{0,254}")
LIMIT = 10
NOTE = ("NZD online listings. Condition and battery labels are the seller’s claims. "
        "Stock counts, fulfilment and price update times unknown.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def text(value):
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError("Missing or unreadable product text")
    return value.strip()


def available(row):
    if type(row["available"]) is not bool:
        raise ValueError("Unknown availability flag")
    return row["available"]


def cents(value):
    if type(value) is not int or value < 0:
        raise ValueError("Expected integer cents")
    return f"{value // 100}.{value % 100:02d}"


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def suggestions(data, query="", *, skipped=None):
    if skipped is None:
        skipped = []
    products = data["resources"]["results"]["products"]
    if not isinstance(products, list) or len(products) > LIMIT:
        raise ValueError("Changed suggestion list")
    if not products and data != {"resources": {"results": {"products": []}}}:
        raise ValueError("Unrecognised empty suggestion response")
    # A handle with conflicting prices or availability has no reliable first row.
    by_handle = {}
    for product in products:
        if isinstance(product, dict) and isinstance(product.get("handle"), str):
            handle = product["handle"].strip()
            if by_handle.setdefault(handle, product) != product:
                by_handle[handle] = None
    rows, seen = [], set()
    for pos, product in enumerate(products, 1):
        try:
            handle = text(product["handle"])
            title = text(product["title"])
            if not HANDLE.fullmatch(handle) or handle in seen or by_handle[handle] is None:
                raise ValueError("Invalid or repeated handle")
            low, high = product.get("price_min"), product.get("price_max")
            if low is not None or high is not None:
                if (not all(isinstance(v, str) and re.fullmatch(r"[0-9]+\.[0-9]{2}", v) for v in (low, high))
                        or int(low.replace(".", "")) > int(high.replace(".", ""))):
                    raise ValueError("Invalid price range")
            rows.append(dict(title=title, handle=handle, url=PRODUCT + handle,
                             title_contains_query=plain(query) in plain(title),
                             price_min_nzd=low, price_max_nzd=high,
                             available=available(product) if "available" in product else None))
            seen.add(handle)
        except (ValueError, KeyError, TypeError):
            name = (product.get("handle") or product.get("title")) if isinstance(product, dict) else None
            skipped.append(f"suggestion {pos} ({name or 'unknown handle'})")
    if products and not rows:
        raise ValueError("No verifiable suggestions")
    return rows


def variant(item, by_id, names, product, handle):
    ident = item["id"]
    values = item["options"]
    if (type(ident) is not int or ident <= 0 or not isinstance(values, list)
            or len(values) != len(names)):
        raise ValueError("Invalid variant identity or options")
    # Join on the variant ID. Different grades can share a price.
    other = by_id[ident]
    sku = item.get("sku")
    price = cents(item["price"])
    if (other["product_id"] != product["id"] or other["price_currency"] != "NZD"
            or other["price"] != price or other["sku"] != sku
            or values != [other[f"option{i}"] for i in range(1, len(names)+1)]):
        raise ValueError("Variant price, currency, SKU or options disagree")
    return dict(title=product["title"], sku=None if sku in (None, "") else text(sku),
                options=dict(zip(names, map(text, values))), price_nzd=price,
                available=available(item), url=PRODUCT + handle + "?variant=" + str(ident))


def variants(data, product, handle, *, skipped=None):
    if skipped is None:
        skipped = []
    title = text(data["title"])
    if (data["handle"] != handle or product["handle"] != handle or product["id"] != data["id"]
            or product["title"] != title):
        raise ValueError("Product feeds disagree")
    options = data["options"]
    items = data["variants"]
    if (not isinstance(options, list) or not 1 <= len(options) <= 3
            or not isinstance(items, list) or not items or len(items) >= 250):
        raise ValueError("Missing or possibly truncated options or variants")
    names = [text(opt["name"]) for opt in options]
    if len(set(names)) != len(names):
        raise ValueError("Duplicate option name")
    checks = product["variants"]
    if not isinstance(checks, list) or len(checks) != len(items):
        raise ValueError("Variant counts disagree")
    by_id = {}
    for check in checks:
        if isinstance(check, dict) and type(check.get("id")) is int:
            ident = check["id"]
            # An ambiguous cross-check cannot verify either price.
            by_id[ident] = check if ident not in by_id else None
    # Only the .js feed supplies availability. Repeated IDs there are ambiguous too.
    counts = Counter(v["id"] for v in items if isinstance(v, dict) and type(v.get("id")) is int)
    rows, amounts = [], []
    for pos, item in enumerate(items, 1):
        try:
            row = variant(item, by_id, names, product, handle)
            if counts[item["id"]] != 1:
                raise ValueError("Duplicate variant")
            amounts.append(item["price"])
            rows.append(row)
        except (ValueError, KeyError, TypeError):
            ident = item.get("id") if isinstance(item, dict) else None
            skipped.append(f"variant {pos} (ID {ident or 'unknown'})")
    if not rows:
        raise ValueError("No verifiable product variants")
    for index, option in enumerate(options, 1):
        if option["position"] != index or not isinstance(option["values"], list):
            raise ValueError("Invalid option values")
        declared = set(option["values"])
        found = {r["options"][names[index - 1]] for r in rows}
        if not found <= declared or (not skipped and declared != found):
            raise ValueError("Incomplete option values")
    # Missing rows may explain a missing extreme or the only available option.
    low, high = data["price_min"], data["price_max"]
    cents(low)
    cents(high)
    any_available = any(r["available"] for r in rows)
    listed = available(data)
    if (min(amounts) < low or max(amounts) > high or (any_available and not listed)
            or (not skipped and (min(amounts), max(amounts), any_available) != (low, high, listed))):
        raise ValueError("Product summary and variants disagree")
    return rows


def fetch_json(url, **kwargs):
    body, _, final = nzfetch.fetch_bytes(url, accept="application/json,*/*", expect_json=True, **kwargs)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != HOST or actual.port not in (None, 443)
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or parse_qs(actual.query, keep_blank_values=True) != parse_qs(expected.query, keep_blank_values=True)):
        raise ValueError("Redirect changed the requested URL or filters")
    return json.loads(body)


def read_feed(url):
    data = fetch_json(url, allowed_hosts=[HOST], max_bytes=2_000_000, timeout=15)
    if not isinstance(data, dict) or data.get("error") or data.get("errors"):
        raise ValueError("Invalid or failed feed")
    return data


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="action", required=True)
    find = commands.add_parser("suggest", allow_abbrev=False, help="up to ten product suggestions")
    find.add_argument("keywords")
    product = commands.add_parser("variants", allow_abbrev=False, help="storage, colour, grade, price and availability")
    product.add_argument("handle", help="handle from suggest")
    product.add_argument("--available", action="store_true", help="only options marked available online")
    for command in (find, product):
        command.add_argument("--json", action="store_true")
    url = BASE + "/"

    def meta():
        return provenance(url, "Green Gadgets NZ", licence="No open licence identified.")

    try:
        args = parser.parse_args(argv)
        if args.action == "suggest":
            query = args.keywords.strip()
            if not query or not any(c.isalnum() for c in query) or len(query) > 150:
                raise Invalid("Supply product keywords up to 150 characters")
            url = BASE + "/search/suggest.json?" + urlencode({
                "q": query, "resources[type]": "product", "resources[limit]": LIMIT})
        else:
            if not HANDLE.fullmatch(args.handle):
                raise Invalid("Use the product handle from suggest")
            url = PRODUCT + args.handle + ".js"
        data = read_feed(url)
        skipped = []
        if args.action == "suggest":
            rows = suggestions(data, query, skipped=skipped)
            info = dict(meta(), total=None, returned=len(rows), paging_complete=False,
                        note="Suggestions only. NZD ranges can include unavailable options. Check variants for specific prices and stock." if rows else
                             "No suggestions listed. Product availability unknown.")
            if rows and not any(r["title_contains_query"] for r in rows):
                info["note"] += " None of the returned titles contain the search phrase."
        else:
            ajax = url
            url = PRODUCT + args.handle + ".json"
            check = read_feed(url)
            rows = variants(data, check["product"], args.handle, skipped=skipped)
            total = len(rows) + len(skipped)
            count = sum(r["available"] for r in rows)
            if args.available:
                rows = [r for r in rows if r["available"]]
                if not rows and skipped:
                    return error_envelope(6, "Cannot verify availability on a partial listing",
                                          dict(meta(), partial=True, skipped=skipped, skipped_count=len(skipped)))
                if not rows:
                    raise Invalid(f"None of {total} listed options marked available. Omit --available to see all.")
            info = dict(meta(), total=total, returned=len(rows), paging_complete=not skipped,
                        availability_source=ajax, available_count=count, latest_data=None, note=NOTE)
            if skipped:
                info["note"] += " Availability count covers verified options only."
        info.update(partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
        return result_envelope(rows, info)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if isinstance(exc, nzfetch.UnexpectedReply):
            code = 2 if "HTTP 404" in str(exc) and url.endswith(".js") else 6
        return error_envelope(code, str(exc), meta(), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Could not verify Green Gadgets response ({exc})", meta())


def main(argv):
    data = lookup(argv)
    if "--json" not in argv and data["meta"].get("partial"):
        print("Partial listing. Skipped", data["meta"]["skipped_count"], ", ".join(data["meta"]["skipped"]))
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print("Green Gadgets NZ", info["returned"], "of", info["total"] or "unknown total")
        print(info["note"])
        if "available_count" in info:
            print(info["available_count"], "available • product update unknown")
            print(info["availability_source"])
        for r in data["results"]:
            if "handle" in r:
                print(r["title"], r["handle"], r["url"], sep=" • ")
                if r["price_min_nzd"] is not None:
                    print("NZD", r["price_min_nzd"], "to", r["price_max_nzd"])
                if r["available"] is not None:
                    print("Product marked available" if r["available"] else "Product marked unavailable")
            else:
                print(r["title"], "• listed available" if r["available"] else "• listed unavailable")
                print(" • ".join(f"{key} {value}" for key, value in r["options"].items()))
                print("SKU", r["sku"] or "unknown", "NZD", r["price_nzd"], r["url"])
        print(info["source_url"], "retrieved", info["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
