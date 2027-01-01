#!/usr/bin/env python3
"""Read Discount Office NZ unit prices and public quantity breaks."""
import argparse
from datetime import date, datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qs, urlencode, urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

HOST = "discountoffice.co.nz"
BASE = "https://" + HOST
HANDLE = re.compile(r"[a-z0-9][a-z0-9_-]{0,249}")
NOTE = ("NZD per listed product or pack. No member discounts or shipping. Missing quantity table "
        "means discounts unknown. Offer expiry is metadata, not a price guarantee. Update time unknown.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def read_source(url, *, as_json=False):
    data, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts=[HOST], timeout=12 if as_json else 15, max_bytes=300_000 if as_json else 2_000_000,
        accept="application/json,*/*" if as_json else "*/*", expect_json=as_json)
    requested, received = urlsplit(url), urlsplit(final)
    if (received.scheme != "https" or received.netloc != HOST
            or received.path.removesuffix("/") != requested.path.removesuffix("/")
            or parse_qs(received.query, keep_blank_values=True, errors="strict")
            != parse_qs(requested.query, keep_blank_values=True, errors="strict")):
        raise ValueError("Redirect changed the requested page or search")
    body = data.decode("utf-8-sig")
    return json.loads(body) if as_json else body


def clean(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def search_text(value):
    # Keep model and SKU separators. A space can broaden the site's match.
    value = unicodedata.normalize("NFC", value.strip())
    value = re.sub("[\u2010-\u2015\u2212]", "-", value)
    value = re.sub("[\u2018-\u201b\u02bc]", "'", value)
    return re.sub('[\u201c-\u201f]', '"', value)


def suggestions(data, skipped):
    items = data["resources"]["results"]["products"]
    if data.get("error") or data.get("errors"):
        raise ValueError("Suggestion service error")
    if items == []:
        if data != {"resources": {"results": {"products": []}}}:
            raise ValueError("Unconfirmed empty suggestion response")
        return []
    if not isinstance(items, list) or not 1 <= len(items) <= 5:
        raise ValueError("Unexpected product suggestions")
    rows = []
    for position, item in enumerate(items, 1):
        try:
            handle = item["handle"]
            title = item["title"].strip()
            if (not title or "\ufffd" in title or not HANDLE.fullmatch(handle)
                    or any(row["handle"] == handle for row in rows)):
                raise ValueError("Invalid or repeated suggestion")
        except (KeyError, AttributeError, TypeError, ValueError):
            label = (item.get("handle") or item.get("title")) if isinstance(item, dict) else None
            skipped.append(f"{position} ({label[:100]})" if isinstance(label, str) and label else str(position))
            continue
        rows.append(dict(title=title, handle=handle, url=BASE + "/products/" + handle))
    return rows


def money(amount):
    if not re.fullmatch(r"\$(?:\d+|\d{1,3}(?:,\d{3})+)\.\d\d", amount):
        raise ValueError("Unrecognised dollar amount")
    return amount[1:].replace(",", "")


def price_pair(inc, ex):
    inc, ex = money(inc), money(ex)
    if not 0 < float(ex) <= float(inc):
        raise ValueError("Check GST columns")
    return dict(inc_gst_nzd=inc, ex_gst_nzd=ex)


def tiers(page, base, low, skipped=None):
    if 'id="tieres"' not in page:
        if low or ">QTY</th>" in page:
            raise ValueError("Missing quantity table")
        return None
    table, = re.findall(r'id="tieres"[^>]*>\s*<table\b[^>]*>(.*?)</table>', page, re.S)
    header, body = table.split("</thead>")
    if clean(header) != "QTY inc. GST ex. GST" or "rowspan" in table or "colspan" in table:
        raise ValueError("Unexpected quantity columns")
    # Read the printed amounts. The ex-GST cell's data attribute repeats the inc-GST price.
    rows = []
    expected = 1
    lines = re.findall(r"<tr>(.*?)</tr>", body, re.S)
    for pos, line in enumerate(lines, 1):
        qty, inc, ex = [clean(c) for c in re.findall(r"<td\b[^>]*>(.*?)</td>", line, re.S)]
        match = re.fullmatch(r"(\d+)(?:-(\d+)|(\+))?", qty)
        if not match or int(match[1]) != expected:
            raise ValueError("Gap or overlap in quantity breaks")
        end = int(match[2] or match[1])
        if end < expected:
            raise ValueError("Invalid quantity range")
        expected = None if match[3] else end + 1
        try:
            pair = price_pair(inc, ex)
        except ValueError:
            # Both endpoints must still verify against the displayed prices.
            if skipped is None or pos in (1, len(lines)):
                raise
            skipped.append(f"quantity {qty} (unverified prices)")
            continue
        rows.append(dict(quantity=qty, **pair))
    if (expected is not None or len(lines) != body.count("<tr") or len(lines) * 3 != body.count("<td")
            or not base.items() <= rows[0].items() or not low or not low.items() <= rows[-1].items()):
        raise ValueError("Quantity table incomplete or inconsistent with display prices")
    return rows


def product(page, url, today, skipped=None):
    # Ignore script strings that look like markup, but keep the structured offer.
    page = re.sub(r'<!--.*?-->|<script\b(?! type="application/ld\+json").*?</script>|<template\b.*?</template>',
                  "", page, flags=re.I | re.S)
    if "</html>" not in page:
        raise ValueError("Incomplete listing")
    title, = re.findall(r'<h1 class="product-title">(.*?)</h1>', page, re.S)
    sku, = re.findall(r'<span class="variant-sku">([^<]+)</span>', page)
    docs = re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)
    listings = [d for raw in docs if '"offers"' in raw
                and (d := json.loads(raw)).get("@type") in ("Product", "ProductGroup")]
    if len(listings) != 1:
        raise ValueError("Expected one structured listing")
    detail = listings[0]
    if not clean(title) or clean(title) != detail["name"] or not clean(sku) or "\ufffd" in title + sku:
        raise ValueError("Check listing title and SKU")
    grouped = detail["@type"] == "ProductGroup"
    if grouped:
        matches = [v for v in detail["hasVariant"] if v["sku"] == clean(sku)]
        if len(matches) != 1:
            raise ValueError("Cannot identify a unique displayed variant")
        detail = matches[0]
        if not detail["name"].startswith(clean(title) + " - ") or "\ufffd" in detail["name"]:
            raise ValueError("Unexpected variant title")
    offer = detail["offers"]
    brand = detail.get("brand", listings[0].get("brand"))
    brand = brand.get("name") if isinstance(brand, dict) else None
    gtin = detail.get("gtin13")
    pattern = re.escape(url) + (r"\?variant=[0-9]+" if grouped else "")
    if (detail["@type"] != "Product" or clean(sku) != detail["sku"] or offer["@type"] != "Offer"
            or not re.fullmatch(pattern, offer["url"]) or offer["priceCurrency"] != "NZD"):
        raise ValueError("Check product, SKU and currency")
    expiry = offer.get("priceValidUntil")
    if expiry is not None:
        date.fromisoformat(expiry)
    # Related cartridges below the form can each have their own price and table.
    pricing, = re.findall(r'<div class="product-pricing">(.*?)<div class="product-form--regular"', page, re.S)
    main, = re.findall(r'<div class="price--main" data-price>(.*?)</div>', pricing, re.S)
    match = re.fullmatch(r"(\S+) (\S+) inc\. GST ex\. GST(?: or as low as (\S+) (\S+))?", clean(main))
    if not match:
        raise ValueError("Unexpected primary prices")
    base = price_pair(match[1], match[2])
    if base["inc_gst_nzd"] != offer["price"]:
        raise ValueError("Headline and offer prices disagree")
    low = price_pair(match[3], match[4]) if match[3] else None
    return dict(title=detail["name"], sku=clean(sku), price_valid_until=expiry,
                brand=brand if isinstance(brand, str) and "\ufffd" not in brand else None,
                gtin13=gtin if isinstance(gtin, str) and re.fullmatch("[0-9]{13}", gtin) else None,
                **base, quantity_breaks=tiers(pricing, base, low, skipped))


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, argument in (("search", "keyword"), ("product", "handle")):
        command = commands.add_parser(name, allow_abbrev=False)
        command.add_argument(argument)
        if name == "search":
            command.add_argument("--literal", action="store_true", help="Preserve the original search punctuation")
        command.add_argument("--json", action="store_true")
    url = BASE + "/"

    def meta():
        return provenance(url, "Discount Office", licence="Copyright Adamco Limited. No open licence identified.")

    try:
        args = parser.parse_args(argv)
        skipped = []
        if args.command == "search":
            keyword = args.keyword.strip() if args.literal else search_text(args.keyword)
            if not 1 <= len(keyword) <= 100 or (not args.literal and not keyword.strip("\"' ")):
                raise Invalid("Supply a keyword of 1–100 characters")
            url = BASE + "/search/suggest.json?" + urlencode({
                "q": keyword, "resources[type]": "product", "resources[limit]": 5})
            rows = suggestions(read_source(url, as_json=True), skipped)
            info = dict(meta(), total=None, paging_complete=False,
                        note="Suggestions only. No catalogue count or update date.")
            if skipped and not rows:
                info.update(returned=0, partial=True, skipped_count=len(skipped), skipped=skipped)
                return error_envelope(6, "No readable suggestions. Skipped " + ", ".join(skipped), info)
            if not rows:
                info["note"] = "No suggestions listed. Availability unknown. " + info["note"]
            if skipped:
                info["note"] += f" Skipped {len(skipped)} invalid or repeated suggestions at positions {', '.join(skipped)}."
        else:
            if not HANDLE.fullmatch(args.handle):
                raise Invalid("Provide the product handle from search")
            url = BASE + "/products/" + args.handle
            page = read_source(url)
            today = datetime.now(NZ).date()
            rows = [product(page, url, today, skipped)]
            info = dict(meta(), total=1, paging_complete=True, note=NOTE)
            expiry = rows[0]["price_valid_until"]
            if expiry and date.fromisoformat(expiry) < today:
                info["note"] = "Expired offer. Historical prices only. " + NOTE
            if skipped:
                info["note"] += f" Skipped {len(skipped)} price rows ({', '.join(skipped)})."
        return result_envelope(rows, dict(info, returned=len(rows), partial=bool(skipped),
                                          skipped_count=len(skipped), skipped=skipped))
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), meta(), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Could not verify Discount Office data ({exc})", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print(info["returned"], "returned.", info["note"])
        for r in data["results"]:
            if "handle" in r:
                print(r["title"], r["handle"], r["url"], sep=" • ")
                continue
            print(r["title"], "• SKU", r["sku"], "• offer valid until", r["price_valid_until"] or "unknown")
            if r["brand"] or r["gtin13"]:
                print("Brand", r["brand"] or "unknown", "• GTIN-13", r["gtin13"] or "unknown")
            print("Quantity | NZD inc. GST | NZD ex. GST")
            print("Listed price", r["inc_gst_nzd"], r["ex_gst_nzd"], sep=" | ")
            for line in r["quantity_breaks"] or []:
                print(line["quantity"], line["inc_gst_nzd"], line["ex_gst_nzd"], sep=" | ")
        print(info["source_url"], "retrieved", info["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
