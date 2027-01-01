#!/usr/bin/env python3
"""Read Lighting Direct NZ showroom labels for one product handle."""
import argparse
from collections import Counter
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import provenance, result_envelope, error_envelope

HOST = "lightingdirect.co.nz"
BASE = "https://" + HOST
RIGHTS = "© Lighting Direct Limited. Personal, informational or non-commercial use subject to site terms."
NOTE = ("Stock update time unknown. Click & Collect describes the showroom service. "
        "No quantities or pickup guarantees.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch_text(url, **options):
    raw, _, final = nzfetch.fetch_bytes(url, expect_json=False, **options)
    if final.removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Unexpected destination for requested page")
    return raw.decode("utf-8", errors="replace")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def attribute(tag, name):
    value, = re.findall(r'\sdata-' + name + r'="([^"]*)"', tag)
    return clean(value)


def card(block, collection, counts):
    tag, _, body = block.partition(">")
    key = attribute(tag, "location-id")
    # Count the location even if the stock label is damaged.
    counts[key] += 1
    name = attribute(tag, "name")
    address = attribute(tag, "address")
    available = attribute(tag, "available")
    service = attribute(tag, "click-collect")
    displayed = {}
    for field in ("name", "address", "status"):
        value, = re.findall(r'<p class="ld-sa__card-' + field + r'">(.*?)</p>', body, re.S)
        displayed[field] = clean(value)
    stock = {"true": "In stock", "false": "Out of stock"}.get(available)
    if (not key.isdigit() or not name or not address or "\ufffd" in block or "</li>" not in block
            or re.search(r"<(?:s|strike|del)\b|line-through", block, re.I)
            or displayed != dict(name=name, address=address, status=stock)
            or service != str(collection).lower()
            or ("Online Click & Collect unavailable" in clean(body)) == collection):
        raise ValueError("Inconsistent showroom label")
    return dict(location_id=key, showroom=name, address=address, stock=stock,
                supports_click_collect=collection)


def matches_store(row, store):
    if store in plain(row["showroom"]):
        return True
    # Match the locality and postcode, avoiding street names such as Hastings Street in Napier.
    area = re.search(r",\s*([^,]+) (\d{4})$", row["address"])
    return bool(area and store in (plain(area[1]), area[2], plain(area[1]) + " " + area[2]))


def parse(page, path):
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.I | re.S)
    if ('</html>' not in page or re.search(r"""\brel\s*=\s*['"]?next\b""", page, re.I)
            or re.findall(r'rel="canonical"\s+href="([^"]+)"', page) != [BASE + path]):
        raise ValueError("Unexpected product or incomplete page")
    title, = re.findall(r"<h1>(.*?)</h1>", page, re.S)
    sku = re.findall(r'data-testid="product-sku"\s*>([^<]+)</span>', page)
    (tag, drawer), = re.findall(r'<ld-store-availability\b([^>]*)>(.*?)</ld-store-availability>', page, re.S)
    variant = attribute(tag, "variant-id")
    selected, = re.findall(r'<input\b[^>]*ref="variantId"\s+value="(\d+)"', page.split("<ld-store-availability", 1)[0])
    if not clean(title) or "\ufffd" in title or attribute(tag, "product-url") != path or variant != selected:
        raise ValueError("Inconsistent product or variant")
    flags = re.findall(r'\sdata-collect-only="([^"]*)"', tag)
    delivery = re.findall(r'<div class="ld-sa__delivery rte">(.*?)</div>', drawer, re.S)
    collect_only = None
    if len(delivery) == 1 and "\ufffd" not in delivery[0]:
        message = plain(clean(delivery[0]))
        restricted = "this oversized item is available for in store collection only"
        if flags == ["true"] and message.rstrip(".") == restricted:
            collect_only = True
        elif (flags == ["false"] and message.startswith("free shipping on online orders over $")
              and "collection only" not in message):
            collect_only = False
    groups = re.split(r'<p class="ld-sa__group">([^<]+)</p>', drawer)
    if ([clean(name) for name in groups[1::2]] != ["Available for Click & Collect", "Our other showrooms"]
            or 'data-no-results' not in groups[-1]):
        raise ValueError("Incomplete store groups")
    candidates, skipped, empty = [], [], []
    counts = Counter()
    total = 0
    for collection, group in zip((True, False), groups[2::2]):
        listing, = re.findall(r'<ul class="ld-sa__store-list[^"]*"[^>]*>(.*?)</ul>', group, re.S)
        blocks = re.split(r'<li\b', listing)[1:]
        if not blocks:
            if listing.strip():
                raise ValueError("Unrecognised store group")
            empty.append("Click & Collect" if collection else "other showrooms")
        for block in blocks:
            total += 1
            label = re.search(r'data-name="([^"]+)"', block)
            ident = f"card {total} ({clean(label[1]) if label else 'unknown store'})"
            try:
                candidates.append((ident, card(block, collection, counts)))
            except ValueError:
                skipped.append(ident)
    rows = []
    for ident, row in candidates:
        if counts[row["location_id"]] > 1:
            skipped.append(ident)
        else:
            rows.append(row)
    if not rows:
        raise ValueError("No verifiable showroom records")
    note = NOTE
    if collect_only:
        note += " This product is available for in-store collection only."
    elif collect_only is None and (flags or delivery):
        note += " Could not verify collection restrictions."
    if empty:
        note += " Blank showroom group: " + ", ".join(empty) + ". Stock and total unknown."
    sku_value = clean(sku[0]) if len(sku) == 1 else ""
    return rows, dict(product=clean(title), sku=sku_value if sku_value and "\ufffd" not in sku_value else None,
                      variant_id=variant, collect_only=collect_only, total=None if empty else total, partial=bool(skipped or empty), skipped=skipped,
                      skipped_count=len(skipped), paging_complete=not empty, updated_at=None, note=note)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("handle", help="last part of the NZ product path, without query parameters")
    parser.add_argument("--store", help="part of a showroom name, city or four-digit postcode")
    parser.add_argument("--json", action="store_true")
    url = BASE + "/"

    def meta():
        return provenance(url, "Lighting Direct Limited", licence=RIGHTS)

    try:
        args = parser.parse_args(argv)
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,199}", args.handle):
            raise Invalid("Supply the handle after /products/ without parameters")
        store = plain(args.store)
        if args.store is not None and not store:
            raise Invalid("Supply a showroom name")
        path = "/products/" + args.handle
        url = BASE + path
        page = fetch_text(url, allowed_hosts=[HOST], timeout=15, max_bytes=2500000)
        rows, detail = parse(page, path)
        selected = [r for r in rows if matches_store(r, store)]
        if rows and not selected:
            if detail["partial"]:
                raise ValueError("No verified match in partial results")
            raise Invalid("No matching showroom. Omit --store to list all.")
        return result_envelope(selected, dict(meta(), **detail, returned=len(selected)))
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        if isinstance(exc, nzfetch.UnexpectedReply) and exc.status == 404:
            return error_envelope(2, "Product page not found (HTTP 404). Check the product handle.", meta())
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), meta(), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Could not verify showroom availability ({exc})", meta())


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(m["product"], "• SKU", m["sku"] or "unknown", "• variant", m["variant_id"])
        total = m["total"] if m["total"] is not None else "unknown"
        print(m["returned"], "of", total, "showrooms on one page.", m["note"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        for r in data["results"]:
            print(r["showroom"], r["address"], r["stock"],
                  "Click & Collect showroom" if r["supports_click_collect"] else "No online Click & Collect", sep=" • ")
        print(m["source_url"], "retrieved", m["retrieved_at"], RIGHTS)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
