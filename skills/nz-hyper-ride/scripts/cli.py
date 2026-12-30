#!/usr/bin/env python3
"""Read Hyper Ride NZ option prices and stock messages from a product URL."""
import argparse
from collections import Counter
from decimal import Decimal
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "www.hyperride.co.nz"
BASE = "https://" + HOST
PRODUCT = re.compile(re.escape(BASE) + r"/product/([1-9][0-9]{0,9})/[a-zA-Z0-9_-]{1,250}")
NOTE = ("NZD including GST where applicable. Stock and dispatch labels only. No delivery promise, "
        "promotion eligibility, stock counts or update date.")
# rel can contain several space-separated link types.
NEXT_LINK = re.compile(r"""<(?:a|link)\b[^>]*\srel\s*=\s*(?:["'](?:[^"']*\s)?)?next(?=[\s"'>])""", re.I)
PAGE_LINK = re.compile(r"""<(?:a|link)\b[^>]*\shref\s*=\s*["']?[^\s"'<>]*(?:\?|&(?:amp;)?)page=\d+""", re.I)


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


def matches_variation(term, variation):
    # Avoid matching e.g. Small in Xsmall, or size 1 in 10 or 1.5.
    name = plain(variation)
    if re.fullmatch(r"us [0-9]+(?:[.][0-9]+)?", term):
        name = re.sub(r"\bus (?:kids|womens|mens|youth|toddler) (?=\d)", "us ", name)
    boundary = r"(?!\w|[./⁄]\d|\s+\d+[/⁄]\d)" if term[-1].isdigit() else r"(?!\w)"
    return re.search(r"(?<!\w)(?<!\d[./⁄])" + re.escape(term) + boundary, name) is not None


def label(value):
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError("Unreadable label")
    return " ".join(value.split())


def amount(value):
    if type(value) not in (int, Decimal) or not re.fullmatch(r"[0-9]+(?:\.[0-9]{1,2}0*)?", str(value)):
        raise ValueError("Invalid price precision")
    return f"{value:.2f}"


def option_row(option, product_id):
    if (option["productId"] != product_id or type(option["id"]) is not int or option["id"] <= 0
            or option["isDefaultOption"] is not False):
        raise ValueError("Unexpected product or option")
    name = option.get("name")
    variation = label(name) if name and name.strip() else None
    status = option.get("stockStatusText")
    if status:
        status = " ".join(html.unescape(re.sub(r"<[^>]*>", " ", status)).split())
    current = previous = None
    if option["priceOnApplication"] is False:
        current = amount(option["price"])
        # The storefront uses salePrice for the crossed-out amount only under this condition.
        if Decimal(amount(option["specialPrice"])) > 0 and Decimal(amount(option["listPrice"])) > option["specialPrice"]:
            previous = amount(option["salePrice"])
            if Decimal(previous) <= Decimal(current):
                raise ValueError("Crossed-out and current prices disagree")
    elif option["priceOnApplication"] is not True:
        raise ValueError("Unknown price type")
    sku = option.get("n2DSProductCode")
    # SKU is optional. Its absence cannot invalidate a verified price or size.
    if not isinstance(sku, str) or not sku.strip() or "\ufffd" in sku:
        sku = None
    return dict(option_id=option["id"], sku=label(sku) if sku else None,
                variation=variation, price_nzd=current, was_nzd=previous,
                price_on_application=option["priceOnApplication"], stock_label=status or None)


class AmbiguousFields(dict):
    """JSON object with repeated keys. Quarantine at its own level."""


def unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        return AmbiguousFields(fields)
    return fields


def parse(page, url):
    if "</html>" not in page or f'<link rel="canonical" href="{url}"' not in page:
        raise ValueError("Incomplete or redirected page")
    visible = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.S | re.I)
    if re.search(r"\b(?:under maintenance|service unavailable|temporarily (?:offline|unavailable)|unable to load)\b",
                 " ".join(html.unescape(re.sub(r"<[^>]*>", " ", visible)).split()), re.I):
        raise ValueError("Product page unavailable")
    if NEXT_LINK.search(page) or PAGE_LINK.search(page):
        raise ValueError("Unexpected pagination")
    for marker in ('itemprop="priceCurrency" content="NZD"', 'selectedOption.price | currency',
                   'selectedOption.specialPrice > 0 && selectedOption.listPrice > selectedOption.specialPrice',
                   'selectedOption.salePrice | currency', 'v-html="stockStatusText"',
                   'v-for="(item, index) in product.options"'):
        if marker not in page:
            raise ValueError("Unexpected product template")
    start, = re.finditer(r"var productData\s*=\s*", page)
    decoder = json.JSONDecoder(parse_float=Decimal, object_pairs_hook=unique_fields)
    product, end = decoder.raw_decode(page, start.end())
    if isinstance(product, AmbiguousFields) or any(product.get(key) for key in ("error", "errors", "next")):
        raise ValueError("Incomplete product data")
    if product["package"] is True:
        raise Invalid("Package selections are not covered. Supply an individual product link.")
    if product["id"] != int(PRODUCT.fullmatch(url)[1]) or product["package"] is not False:
        raise ValueError("Product identity mismatch")
    options = product["options"]
    if not isinstance(options, list):
        raise ValueError("Missing product options")
    rows, skipped = [], []
    ids = Counter(o["id"] for o in options if isinstance(o, dict) and type(o.get("id")) is int)
    for pos, option in enumerate(options, 1):
        try:
            if isinstance(option, AmbiguousFields):
                raise ValueError("Duplicate option field")
            row = option_row(option, product["id"])
            if ids[option["id"]] != 1 or len(options) > 1 and not row["variation"]:
                raise ValueError("Ambiguous option")
            rows.append(row)
        except (ValueError, KeyError, TypeError, AttributeError):
            name = option.get("name") if isinstance(option, dict) else None
            skipped.append(name.strip() if isinstance(name, str) and name.strip() else f"option {pos}")
    if not options:
        if (not page[end:].lstrip().startswith(";") or 'v-for="(item, index) in product.options"' not in visible
                or re.search(r"maintenance|unable to load|unavailable|temporarily offline", visible, re.I)):
            raise ValueError("Unexpected empty selector")
    elif not rows:
        raise ValueError("No verifiable options")
    info = dict(title=label(product["name"]), total=len(options), returned=len(rows), paging_complete=True,
                skipped=skipped, skipped_count=len(skipped), partial=bool(skipped), note=NOTE)
    if not options:
        info["note"] += " No options listed. Prices and stock unknown."
    return rows, info


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], timeout=15, max_bytes=3_000_000)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != expected.hostname or actual.port not in (None, 443)
            or actual.path.removesuffix("/") != expected.path.removesuffix("/") or actual.query):
        raise ValueError("Redirect changed the requested resource")
    return body.decode("utf-8", "replace")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("url", help="Canonical https://www.hyperride.co.nz/product/... link")
    parser.add_argument("--variation", help="Whole words or size in the option label")
    parser.add_argument("--json", action="store_true")
    url = BASE + "/"

    def meta():
        return provenance(url, "Hyper Ride", licence="Copyright Hyper Ride Limited. All rights reserved.")

    try:
        args = parser.parse_args(argv)
        product_url = args.url
        option_id = None
        if not PRODUCT.fullmatch(product_url):
            base, _, suffix = product_url.rpartition("/")
            if not PRODUCT.fullmatch(base) or not re.fullmatch(r"[1-9][0-9]{0,9}", suffix):
                raise Invalid("Supply the full NZ Hyper Ride product URL without query parameters")
            product_url, option_id = base, int(suffix)
        term = plain(args.variation)
        if args.variation is not None and not term:
            raise Invalid("Supply a variation label or size")
        # A storefront option link adds /{id}. Read the canonical selector
        # and verify that ID locally instead of relying on the default option.
        url = product_url
        page = fetch_text(url)
        rows, info = parse(page, url)
        if option_id or term:
            rows = [r for r in rows if (not option_id or r["option_id"] == option_id)
                    and (not term or matches_variation(term, r["variation"]))]
            info["returned"] = len(rows)
            if not rows:
                message = "No matching listed option. Stock unknown."
                if info["partial"]:
                    message = "Cannot verify option in partial selector. Check skipped options."
                return error_envelope(6 if info["partial"] else 2, message, dict(meta(), **info))
        return result_envelope(rows, dict(meta(), **info))
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if isinstance(exc, nzfetch.UnexpectedReply):
            code = 2 if exc.status == 404 else 6
        return error_envelope(code, str(exc), meta(), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Could not verify Hyper Ride options ({exc})", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], *data["meta"].get("skipped", []), file=sys.stderr)
    else:
        info = data["meta"]
        print("Hyper Ride •", info["title"], "•", info["returned"], "of", info["total"])
        print(info["note"])
        if info["partial"]:
            print("Partial. Skipped", info["skipped_count"], "•", " • ".join(info["skipped"]))
        for row in data["results"]:
            price = "price on application" if row["price_on_application"] else "NZD " + row["price_nzd"]
            if row["was_nzd"]:
                price += " (was " + row["was_nzd"] + ")"
            identity = f"Option {row['option_id']}"
            if row["sku"]:
                identity += " SKU " + row["sku"]
            print(row["variation"] or "No variation label", identity, price,
                  row["stock_label"] or "stock unknown", sep=" • ")
        print(info["source_url"], "retrieved", info["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
