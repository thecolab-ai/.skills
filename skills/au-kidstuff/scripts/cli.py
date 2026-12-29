#!/usr/bin/env python3
"""Read Kidstuff Australia predictive suggestions and storefront variants."""
import html
import argparse
import json
from pathlib import Path
import re
import sys
import unicodedata
from collections import Counter
from urllib.parse import parse_qsl, quote, urlencode, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "www.kidstuff.com.au"
BASE = "https://" + HOST
LIMIT = 5
TERMS = "Ordinary personal, non-commercial browsing only. Kidstuff terms apply."


def unique_fields(pairs):
    # A second field can silently replace a populated result with an empty one.
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return fields


def request_key(url):
    parts = urlsplit(url)
    query = sorted(parse_qsl(parts.query, keep_blank_values=True, errors="strict"))
    return parts.scheme, parts.netloc, parts.path.removesuffix("/"), query


def valid_handle(value):
    return (isinstance(value, str) and 1 <= len(value) <= 255
            and value not in (".", "..") and ".." not in value
            and not any(ch in "/\\?#%@" or ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in value))


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def fetch(url):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], timeout=10, max_bytes=2_000_000,
                                        accept="application/json,*/*", expect_json=True)
    if request_key(final) != request_key(url):
        raise ValueError("Redirect changed the requested resource or parameters")
    return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_fields)


def required(value, kind=str):
    if type(value) is not kind or (kind in (str, list) and not value) or (
        kind is str and not value.strip()
    ):
        raise ValueError(f"expected a non-empty {kind.__name__} field")
    return value


def money(value):
    if not re.fullmatch(r"[0-9]+\.[0-9]{2}", required(value)):
        raise ValueError("unexpected dollar amount")
    return value


def vendor(item):
    value = item.get("vendor")
    return value.strip() if isinstance(value, str) and value.strip() else None


def label(item, fallback):
    if isinstance(item, dict):
        for key in ("sku", "title", "handle"):
            value = item.get(key)
            if isinstance(value, str) and value.strip():
                return value
    return fallback


def check_response(data):
    if not isinstance(data, dict) or "error" in data or "errors" in data or data.get("next"):
        raise ValueError("incomplete storefront response")


def suggestions(data, skipped=None):
    if skipped is None:
        skipped = []
    check_response(data)
    items = data["resources"]["results"]["products"]
    if data == {"resources": {"results": {"products": []}}}:
        return []
    if len(required(items, list)) > LIMIT:
        raise ValueError("unexpected suggestion count")
    counts = Counter(item["handle"] for item in items
                     if isinstance(item, dict) and isinstance(item.get("handle"), str))
    rows = []
    for pos, item in enumerate(items, 1):
        try:
            handle = required(item["handle"])
            if not valid_handle(handle) or counts[handle] != 1:
                raise ValueError("unexpected or repeated product handle")
            low, high = money(item["price_min"]), money(item["price_max"])
            if int(low.replace(".", "")) > int(high.replace(".", "")):
                raise ValueError("inverted price range")
            rows.append(dict(title=required(item["title"]), handle=handle, vendor=vendor(item),
                             url=BASE + "/products/" + quote(handle, safe=""), min_aud=low, max_aud=high,
                             storefront_available=required(item["available"], bool)))
        except (ValueError, KeyError, TypeError):
            skipped.append(label(item, f"Suggestion {pos}"))
    if not rows:
        raise ValueError("no readable suggestions")
    return rows


def variant_index(items, source, skipped):
    if len(required(items, list)) >= 250:
        raise ValueError("possibly capped variant list")
    index = {}
    for pos, item in enumerate(items, 1):
        try:
            key = required(item["id"], int)
        except (ValueError, KeyError, TypeError):
            skipped.append(label(item, f"{source} row {pos}"))
            continue
        # A duplicated ID cannot be joined safely, even for the first occurrence.
        index[key] = None if key in index else item
    return index


def variants(handle, product, ajax, skipped=None):
    if skipped is None:
        skipped = []
    # The dated product feed gives dollars and currency. Ajax gives cents and availability.
    if product["handle"] != handle or ajax["handle"] != handle or (
        required(product["id"], int) != required(ajax["id"], int)
    ):
        raise ValueError("different product returned")
    title = required(product["title"])
    items = variant_index(product["variants"], "Product", skipped)
    index = variant_index(ajax["variants"], "Availability", skipped)
    rows = []
    for key, item in items.items():
        match = index.pop(key, None)
        try:
            if not item or not match or item["price_currency"] != "AUD":
                raise ValueError("inconsistent variants or missing AUD currency")
            price = money(item["price"])
            option = required(item["title"])
            if (int(price.replace(".", "")) != required(match["price"], int)
                    or match["title"] != option or match["sku"] != item["sku"]
                    or match["barcode"] != item["barcode"]):
                raise ValueError("storefront price or variant identity disagrees with product feed")
            barcode = item["barcode"] or None
            if barcode is not None and not isinstance(barcode, str):
                raise ValueError("unexpected barcode format")
            rows.append(dict(title=title, variant=option, vendor=vendor(product),
                             sku=required(item["sku"]), barcode=barcode,
                             price_aud=price, storefront_available=required(match["available"], bool),
                             updated_at=None,
                             url=f"{BASE}/products/{quote(handle, safe='')}?variant={key}"))
        except (ValueError, KeyError, TypeError):
            skipped.append(label(item or match, f"Variant {key}"))
    for key, item in index.items():
        skipped.append(label(item, f"Variant {key}"))
    if not rows:
        raise ValueError("no consistent variants in the two feeds")
    return rows


def lookup(argv):
    parser = Parser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, argument, help_text in (
        ("search", "query", "up to five product suggestions"),
        ("product", "handle", "check variants using a search handle"),
    ):
        command = commands.add_parser(name, help=help_text)
        command.add_argument(argument)
        if name == "product":
            command.add_argument("--code", help="exact SKU or barcode in this product")
        command.add_argument("--json", action="store_true")
    url = BASE + "/"

    def meta():
        return provenance(url, "Kidstuff", licence=TERMS)

    try:
        args = parser.parse_args(argv)
        skipped = []
        if args.command == "search":
            query = args.query.strip()
            if not plain(query) or len(query) > 100:
                raise InputError("enter a keyword of 1–100 characters")
            url = BASE + "/search/suggest.json?" + urlencode({
                "q": query, "resources[type]": "product", "resources[limit]": LIMIT})
            rows = suggestions(fetch(url), skipped)
            # Preserve the storefront's original ranking and literal codes when they work.
            normal = plain(query)
            if not rows and normal != query.casefold() and len(normal) <= 100:
                url = BASE + "/search/suggest.json?" + urlencode({
                    "q": normal, "resources[type]": "product", "resources[limit]": LIMIT})
                rows = suggestions(fetch(url), skipped)
            info = dict(meta(), total=None, paging_complete=False,
                        scope="Suggestions only. No source date or catalogue total supplied.")
            if not rows:
                info["scope"] += " No suggestions listed. Stock unknown."
        else:
            if not valid_handle(args.handle):
                raise InputError("use a product handle from search")
            if args.code is not None and not 1 <= len(args.code.strip()) <= 100:
                raise InputError("enter a product code of 1–100 characters")
            root = BASE + "/products/" + quote(args.handle, safe="")
            url = root + ".json"
            response = fetch(url)
            check_response(response)
            product = response["product"]
            detail = meta()
            url = root + ".js"
            availability = fetch(url)
            check_response(availability)
            rows = variants(args.handle, product, availability, skipped)
            count = len(rows)
            scope = "Listed variants only. Web stock freshness and store stock unknown."
            if args.code is not None:
                rows = [r for r in rows if args.code.strip() in (r["sku"], r["barcode"])]
                if not rows:
                    if skipped:
                        raise ValueError("cannot verify code against incomplete variants")
                    raise InputError("No matching SKU or barcode in this product.")
                scope = "Exact code match in this product only. Web stock freshness and store stock unknown."
            scope += " The storefront can regenerate timestamps on request. Product and price update dates are unknown."
            info = dict(detail, latest_data=None, availability_source=meta(),
                        total=len(rows), variants_checked=count, paging_complete=True, scope=scope)
        info.update(returned=len(rows), partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
        if skipped:
            info["paging_complete"] = False
        return result_envelope(rows, info)
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        if isinstance(exc, nzfetch.UnexpectedReply) and "HTTP 404" in str(exc):
            return error_envelope(6, f"Source not found (HTTP 404). Check the handle. {exc}", meta())
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), meta(), retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, OverflowError) as exc:
        return error_envelope(6, f"Unexpected storefront data ({exc})", meta())


def main(argv):
    result = lookup(argv)
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        info = result["meta"]
        print(f"{info['returned']} returned. {info['scope']}")
        if info["partial"]:
            print("Partial. Skipped", info["skipped_count"], "•", ", ".join(info["skipped"]))
        for row in result["results"]:
            if row["vendor"]:
                print("Vendor", row["vendor"])
            if "sku" in row:
                label = f"{row['variant']} ({row['sku']}) barcode {row['barcode'] or 'unknown'}"
                price = row["price_aud"]
            else:
                label = row["handle"]
                price = row["min_aud"] + "–" + row["max_aud"]
            state = "available" if row["storefront_available"] else "unavailable"
            print(f"{row['title']} • {label} • AUD {price} • storefront flag: {state}\n  {row['url']}")
        print(TERMS)
        print(f"{info['source_url']} retrieved {info['retrieved_at']}")
        if "availability_source" in info:
            source = info["availability_source"]
            print(f"{source['source_url']} retrieved {source['retrieved_at']}")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
