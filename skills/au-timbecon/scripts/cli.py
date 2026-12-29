#!/usr/bin/env python3
"""Check Timbecon Australian woodworking tool prices and branch counts by exact SKU."""
import argparse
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
from source_markup import visible_html

HOST = "www.timbecon.com.au"
ROOT = "https://" + HOST + "/"
BRANCHES = {"M": "Melbourne, VIC", "B": "Balcatta, WA", "P": "Canning Vale, WA"}
NOTE = ("Undated displayed quantities. 10+ means at least ten. Online availability can include "
        "items sourced to order. No reservation, freight or pickup guarantee.")


def normalise(text):
    """Normalise pasted text while preserving SKU separators."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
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


def same_page(url, other):
    requested, actual = urlsplit(url), urlsplit(other)
    return (actual.scheme == "https" and actual.hostname == HOST and actual.port in (None, 443)
            and actual.path.removesuffix("/") == requested.path.removesuffix("/")
            and parse_qs(actual.query, keep_blank_values=True) == parse_qs(requested.query, keep_blank_values=True))


def get(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=12, max_bytes=2_000_000)
    if not same_page(url, final):
        raise ValueError("Redirect changed the requested page or parameters")
    return body.decode("utf-8", "replace")


def require(value, message):
    if not value:
        raise ValueError(message)


def candidate(data):
    found = data["resources"]["results"]["products"]
    if found == [] and data != {"resources": {"results": {"products": []}}}:
        raise ValueError("Unrecognised empty suggestion response")
    require(isinstance(found, list) and len(found) <= 1, "Changed search results")
    if not found:
        return None
    handle = found[0]["handle"]
    require(re.fullmatch(r"[a-z0-9][a-z0-9-]+", handle), "Bad product path")
    return handle


def variant(data, handle, sku, skipped):
    require(data["handle"] == handle and isinstance(data["title"], str) and data["title"].strip()
            and isinstance(data["variants"], list) and data["variants"], "Missing product or variants")
    matches = []
    for pos, entry in enumerate(data["variants"], 1):
        if not isinstance(entry, dict) or not isinstance(entry.get("sku"), str) or not entry["sku"].strip():
            skipped.append(f"variant {pos}")
        elif entry["sku"].upper() == sku:
            matches.append(entry)
    if not matches:
        require(not skipped, "Cannot verify SKU in incomplete variants")
        raise InputError("First suggestion lacks that exact SKU. Other products may exist")
    item, = matches
    require(type(item["id"]) is int and item["id"] > 0 and type(item["available"]) is bool
            and type(item["price"]) is int and item["price"] > 0
            and isinstance(item["title"], str) and item["title"].strip(), "Invalid variant fields")
    return item


def one(pattern, text):
    result, = re.findall(pattern, text, re.S)
    return html.unescape(result).strip()


def parse(page, item, product_url, skipped):
    page = visible_html(page)
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    require("</html>" in page, "Incomplete Timbecon page")
    require(same_page(product_url, one(r'<link rel="canonical" href="([^"]+)">', page)) and
            one(r'<span class="product-sku__value">([^<]+)</span>', page) == item["sku"], "SKU or URL changed")
    price = one(r'<meta property="og:price:amount" content="([^"]+)">', page)
    dollars, cents = divmod(item["price"], 100)
    require(one(r'<meta property="og:price:currency" content="([^"]+)">', page) == "AUD"
            and price in (f"{dollars:,}.{cents:02}", f"{dollars}.{cents:02}"), "Currency or price changed")
    require(one(r'data-variant-available="([^"]+)"', page) == str(item["available"]).lower(),
            "Availability changed")
    # Use only the customer-facing quantity spans. Initial label text can be a placeholder.
    blocks = re.findall(r'<li class="store-availability__row">(.*?)</li>', page, re.S)
    require(0 < len(blocks) <= len(BRANCHES) and page.count('class="store-availability__qty"') <= len(BRANCHES),
            "Missing or additional branches")
    rows, names = [], []
    for block in blocks:
        try:
            name = one(r'<div class="store-availability__store">([^<]+)</div>', block)
            # A damaged quantity on a repeated branch still leaves its count ambiguous.
            names.append(name)
            (code, qty), = re.findall(r'<span class="store-availability__qty" data-store="([A-Z])">([^<]+)</span>', block)
            require(BRANCHES.get(code) == name and re.fullmatch(r"[0-9]|10\+", qty), "Unknown store or stock label")
        except ValueError:
            continue
        rows.append(dict(branch=name, displayed_quantity=qty))
    rows = [r for r in rows if names.count(r["branch"]) == 1]
    require(rows, "No unambiguous branch counts")
    verified = {r["branch"] for r in rows}
    skipped.extend(name for name in BRANCHES.values() if name not in verified)
    compare = item.get("compare_at_price")
    comparison = None
    if type(compare) is int and compare > item["price"]:
        whole, fraction = divmod(compare, 100)
        printed = re.findall(r'<s class="price__was">\$([0-9,.]+)\s*</s>', page)
        if printed in ([f"{whole:,}.{fraction:02}"], [f"{whole}.{fraction:02}"]):
            comparison = f"{whole}.{fraction:02}"
    return rows, f"{dollars}.{cents:02}", comparison


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("sku", help="Exact Timbecon SKU such as N-813219")
    parser.add_argument("--json", action="store_true")
    url = ROOT
    retry = None

    def metadata():
        return provenance(url, "Timbecon", licence="© Timbecon. No open licence stated.")

    try:
        sku = normalise(parser.parse_args(argv).sku).upper()
        if not re.fullmatch(r"[A-Z0-9][A-Z0-9._/-]{0,59}", sku):
            raise InputError("Use an exact Timbecon SKU")
        url = ROOT + "search/suggest.json?" + urlencode({"q": sku, "resources[type]": "product", "resources[limit]": 1})
        handle = candidate(json.loads(get(url), object_pairs_hook=unique_fields))
        if handle is None:
            rows = []
            info = dict(metadata(), sku=sku, returned=0, total=None, paging_complete=False,
                        note="No products suggested. SKU and stock unknown.")
        else:
            product_url = ROOT + "products/" + handle
            url = product_url + ".js"
            data = json.loads(get(url), object_pairs_hook=unique_fields)
            skipped = []
            item = variant(data, handle, sku, skipped)
            url = product_url + "?variant=" + str(item["id"])
            rows, price, comparison = parse(get(url), item, product_url, skipped)
            option = None if item["title"] == "Default Title" else item["title"]
            info = dict(metadata(), sku=item["sku"], product=data["title"], option=option, price_aud=price,
                        online_available=item["available"], latest_data=None, total=len(BRANCHES), paging_complete=True,
                        compare_at_aud=comparison, returned=len(rows), partial=bool(skipped),
                        skipped_count=len(skipped), skipped=skipped,
                        note=NOTE)
        doc = result_envelope(rows, info)
        code = 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        retry = exc.retry_after
        if isinstance(exc, nzfetch.Blocked):
            code, message = 4, f"network error: blocked: {exc}"
        elif isinstance(exc, (nzfetch.UnexpectedReply, nzfetch.ResponseTooLarge)):
            code, message = 6, f"Unexpected response: {exc}"
        else:
            code, message = 5, f"network error: {exc}"
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError) as exc:
        code, message = 6, f"Cannot verify Timbecon product: {exc}"
    if code:
        doc = error_envelope(code, message, metadata(), retry_after=retry)
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif code:
        print(f"Error: {message} ({url})", file=sys.stderr)
    elif not rows:
        print(url, info["retrieved_at"], info["note"])
    else:
        print(url, info["retrieved_at"], NOTE)
        print(f"{info['product']} • {option or 'default'} • {info['sku']} • AUD {price}")
        if comparison:
            print("Compare at AUD", comparison)
        if skipped:
            print("Partial. Skipped", len(skipped), *skipped, sep=" • ")
        print(f"Online available: {info['online_available']} • {len(rows)} branches")
        for r in rows:
            print(r["branch"], r["displayed_quantity"])
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
