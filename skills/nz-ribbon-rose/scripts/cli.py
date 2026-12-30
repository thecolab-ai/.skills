#!/usr/bin/env python3
"""Read option prices and stock from a Ribbon Rose NZ product URL."""
import unicodedata
import argparse
from collections import defaultdict
from decimal import Decimal
import html
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import provenance, result_envelope, error_envelope

HOST = "www.ribbonrose.co.nz"
BASE = "https://" + HOST
PRODUCT = re.compile(re.escape(BASE) + r"/product/([1-9][0-9]{0,9})/[a-z0-9-]{1,240}")
NOTE = ("NZD including GST unless stated otherwise. Online listing only. "
        "Stock quantities, dye lots and item update time unknown.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def label(value):
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError
    return " ".join(html.unescape(value).split())


def option(item, variant, link):
    offer = variant["offers"]
    name = label(variant["name"])
    sku = label(variant["sku"]) if variant.get("sku") else None
    if (variant["@type"] != "Product" or offer["@type"] != "Offer" or offer["url"] != link
            or label(item["name"]) != name or (sku and sku != label(item["n2DSProductCode"]))):
        raise ValueError
    price = offer["price"]
    if (offer["priceCurrency"] != "NZD" or item["currency"]["currencyCode"] != "NZD"
            or type(price) not in (int, Decimal) or type(item["price"]) not in (int, Decimal)
            or not 0 < price < 10**9 or price != item["price"] or price != round(price, 2)
            or any(key in offer for key in ("priceValidUntil", "validFrom", "validThrough"))):
        raise ValueError
    stock = item["inStock"]
    if (type(stock) is not bool or any(item[key] is not False for key in
            ("preSale", "comingSoon", "enquiryOnly", "priceOnApplication"))
            or offer["availability"] != "https://schema.org/" + ("InStock" if stock else "OutOfStock")
            or (stock and "out of stock" in name.casefold())):
        raise ValueError
    gtin = variant.get("gtin")
    if not isinstance(gtin, str) or not re.fullmatch(r"[0-9]{8}|[0-9]{12,14}", gtin):
        gtin = None
    return dict(option=name, sku=sku, gtin=gtin, price_nzd=f"{price:.2f}", unit=label(item["unit"]),
                in_stock=stock, url=link)


def parse(page, url):
    if "</html>" not in page or "All prices are shown in NZD and include GST unless stated otherwise" not in page:
        raise ValueError("Incomplete page or changed price basis")
    raw, = re.findall(r"var productData = (.+);", page)
    data = json.loads(raw, parse_float=Decimal)
    scripts = re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)
    groups = [json.loads(body, parse_float=Decimal) for body in scripts if '"ProductGroup"' in body]
    group, = (g for g in groups if g.get("@type") == "ProductGroup")
    if (group["url"] != url or str(data["id"]) != group["productGroupID"]
            or group["productGroupID"] != PRODUCT.fullmatch(url)[1]):
        raise ValueError("Wrong product returned")
    title = label(group["name"])
    options, offers = data["options"], group["hasVariant"]
    if not isinstance(options, list) or not isinstance(offers, list):
        raise ValueError("Missing option lists")

    # Join by option ID, since the display order can change.
    by_id, by_link = defaultdict(list), defaultdict(list)
    for index, row in enumerate(options, 1):
        key = row.get("id") if isinstance(row, dict) else None
        link = f"{url}?optionid={key}" if type(key) is int and key > 0 else f"option row {index}"
        by_id[link].append(row)
    for index, row in enumerate(offers, 1):
        link = row.get("url") if isinstance(row, dict) else None
        if not isinstance(link, str) or not re.fullmatch(re.escape(url) + r"\?optionid=[1-9][0-9]*", link):
            link = f"offer row {index}"
        by_link[link].append(row)
    rows, skipped = [], []
    for link in dict.fromkeys([*by_id, *by_link]):
        try:
            item, = by_id[link]
            variant, = by_link[link]
            if item["productId"] != data["id"]:
                raise ValueError
            rows.append(option(item, variant, link))
        except (ValueError, KeyError, TypeError, AttributeError):
            for i in range(max(len(by_id[link]), len(by_link[link]))):
                skipped.append(link.split("?")[-1] + (f" duplicate {i}" if i else ""))
    return rows, dict(product=title, total=len(options), offer_count=len(offers), verified=len(rows),
                      skipped_count=len(skipped), skipped=skipped, partial=bool(skipped),
                      paging_complete=True, updated_at=None, note=NOTE)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("url", help="Ribbon Rose NZ product URL, optionally with ?optionid=NUMBER")
    parser.add_argument("--find", help="part of the option name or SKU, or a full listed GTIN")
    parser.add_argument("--json", action="store_true")
    url = BASE + "/"

    def meta():
        return provenance(url, "The Ribbon Rose", licence="© Brook Cherith Ltd. All rights reserved.")

    try:
        args = parser.parse_args(argv)
        base, sep, query = args.url.partition("?")
        if not PRODUCT.fullmatch(base) or (sep and not re.fullmatch(r"optionid=[1-9][0-9]*", query)):
            raise Invalid("Use a full Ribbon Rose NZ /product/ URL with at most one optionid")
        term = plain(args.find) if args.find is not None else ""
        barcode = (args.find or "").strip()
        if args.find is not None and not term:
            raise Invalid("Use a nonblank option name, SKU or GTIN")
        url = base
        raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], timeout=15, max_bytes=6000000)
        if final.removesuffix("/") != url.removesuffix("/"):
            raise ValueError("Redirect changed the requested page")
        page = raw.decode("utf-8")
        rows, detail = parse(page, url)
        selected = [r for r in rows if (not query or r["url"] == args.url)
                    and (term in plain(r["option"]) or term in plain(r["sku"]) or barcode == r["gtin"])]
        if not selected:
            if not rows or detail["partial"]:
                return error_envelope(6, "Cannot verify a match in empty or incomplete options",
                                      dict(meta(), **detail, returned=0))
            raise Invalid("No matching option, SKU or GTIN. Use the base URL without --find for all options.")
        return result_envelope(selected, dict(meta(), **detail, returned=len(selected)))
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), meta(), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Could not verify Ribbon Rose product ({exc})", meta())


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
        return data.get("error", {}).get("code", 0)
    if m.get("partial"):
        print("Partial. Skipped", m["skipped_count"], "option or offer records", *m["skipped"])
    if "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(m["product"], "•", m["returned"], "matches from", m["total"], "options on one page")
        print(m["note"])
        for r in data["results"]:
            print(r["option"], r["sku"] or "SKU unknown", "GTIN " + (r["gtin"] or "unknown"),
                  "$" + r["price_nzd"], r["unit"],
                  "In stock" if r["in_stock"] else "Out of stock", r["url"], sep=" • ")
        print(m["source_url"], "retrieved", m["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
