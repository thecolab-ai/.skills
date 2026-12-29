#!/usr/bin/env python3
"""Check Daleys Australian nursery offers by /buy/ product link or filename."""
import argparse
import html
import json
import re
import sys
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

ROOT = "https://www.daleysfruit.com.au/buy/"
NOTE = ("Undated listings. Keep specials with prices. Repeated SKUs can share stock. "
        "Freight, destination eligibility and final price unknown.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def require(value, message):
    if not value:
        raise ValueError(message)


def plain(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def offer_table(page, count):
    # The first chooser is for this plant. Further tables are for related plants.
    table = re.search(r'<table\b[^>]*>\s*<tbody[^>]*>\s*(<tr data-offer="price".*?)</tbody>', page, re.S)
    require(table, "Missing plant table")
    fields, withdrawn = {}, set()
    inactive = re.compile(r"<(?:s|strike|del)\b|line-through|display\s*:\s*none|visibility\s*:\s*hidden|<[^>]+\shidden\b", re.I)
    for tr in re.findall(r'<tr\b[^>]*>(.*?)</tr>', table[1], re.S):
        raw = re.findall(r"<t[hd]\b[^>]*>.*?</t[hd]>", tr, re.S)
        cells = [plain(x) for x in raw]
        withdrawn.update(i for i, cell in enumerate(raw[1:]) if inactive.search(cell))
        require(len(cells) == count + 1 and cells[0] not in fields, "Changed offer columns")
        fields[cells[0]] = cells[1:]
    require(len(fields) == table[1].count("<tr") and
            set(fields) == {"Price", "Buy", "Availability", "Image", "Specials", "Pot Vol.",
                            "Height", "Propagation Method", "sku"}, "Changed offer labels")
    return fields, withdrawn


def parse(page, url, today):
    page = visible_html(page, keep_scripts=True, prices=True, retain_hidden=r'<(?:tr|td|span)\b')
    require("</html>" in page and "\ufffd" not in page, "Incomplete plant page")
    products = [json.loads(x) for x in re.findall(
        r'<script type="application/ld\+json">(.*?)</script>', page, re.S)]
    plants = [p for p in products if isinstance(p, dict) and p.get("@type") == "Product"]
    require(len(plants) == 1, "Missing or ambiguous product")
    plant = plants[0]
    require(plant["url"] == url and isinstance(plant["name"], str) and plant["name"].strip(),
            "Product link or name mismatch")
    offers = plant["offers"]
    require(isinstance(offers, list) and offers, "Missing offers")
    fields, withdrawn = offer_table(page, len(offers))
    specs = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.I | re.S)
    restrictions = re.findall(r'<b>Quarantine Restrictions to these Areas</b>\s*'
                              r'<span class="daley-product-specifications-values">([^<]+)</span>', specs)
    require(len(restrictions) <= 1, "Ambiguous quarantine text")
    heights = re.findall(r'<b>Max Height \(when in the ground with good conditions\)</b>\s*'
                         r'<span class="daley-product-specifications-values">([^<]+)</span>', specs)
    rows, skipped = [], []
    for i, offer in enumerate(offers):
        sku = fields["sku"][i]
        if isinstance(offer, dict) and offer.get("sku") and sku and offer["sku"] != sku:
            require(offer["sku"] not in fields["sku"], "Changed SKU or offer order")
        try:
            require(re.fullmatch(r"[0-9]+", sku) and offer["sku"] == sku, "Missing or inconsistent SKU")
            require(i not in withdrawn and offer["@type"] == "Offer", "Withdrawn or unverified offer")
            price = offer["price"]
            require(offer["priceCurrency"] == "AUD" and re.fullmatch(r"[0-9]+\.[0-9]{2}", price)
                    and fields["Price"][i].replace(" ", "") == "$" + price, "Inconsistent price")
            until = offer["priceValidUntil"]
            require(date.fromisoformat(until) >= today, "Expired price")
            stock = fields["Availability"][i]
            qty = offer["inventoryLevel"]["valueAvailable"]
            require(type(qty) is int and qty >= 0, "Invalid available quantity")
            if offer["availability"] == "https://schema.org/PreOrder":
                require(qty == 0 and re.fullmatch(r"Pre Order \d+(?:-\d+)? (?:days?|weeks?|months?)", stock),
                        "Unverified preorder or lead time")
            else:
                require(stock == (f"In Stock({qty})" if qty else "Sold Out")
                        and offer["availability"].endswith("/InStock" if qty else "/OutOfStock"),
                        "Unverified availability")
            special = fields["Specials"][i]
            if "eligibleQuantity" in offer:
                discount = offer["eligibleQuantity"]
                minimum = discount["minValue"]
                require(type(minimum) is int and minimum > 0 and discount.get("value", minimum) == minimum,
                        "Invalid discount quantity")
                label = f"Buy {minimum}+ @${price}ea"
                require(discount.get("description", label) == label and
                        (special == label or special.startswith(label + " ")), "Unverified discount")
                if "usually:" in special:
                    require(f"usually:${discount['priceOriginal']}ea" in special.split(), "Inconsistent usual price")
            else:
                require(not re.search(r"\bBuy\b|usually:", special, re.I), "Missing discount terms")
                # A damaged sibling must still have evidence of a quantity
                # restriction before treating this price as the single.
                for j, other in enumerate(fields["sku"]):
                    if j != i and other == sku:
                        require((isinstance(offers[j], dict) and "eligibleQuantity" in offers[j])
                                or re.match(r"Buy [1-9]\d*\+ @\$\d+\.\d{2}ea\b", fields["Specials"][j]),
                                "Unexplained duplicate SKU")
            rows.append(dict(sku=sku, price_aud=price, special=special or None, price_valid_until=until,
                             availability=stock, pot_volume=fields["Pot Vol."][i] or None,
                             height=fields["Height"][i] or None, propagation=fields["Propagation Method"][i] or None))
        except (ValueError, KeyError, TypeError, AttributeError):
            skipped.append(dict(column=i + 1, sku=sku))
    require(rows, "No verified offers")
    return rows, dict(plant=plain(plant["name"]), quarantine_areas=plain(restrictions[0]) if restrictions else None,
                      max_height_in_ground=plain(heights[0]) if len(heights) == 1 else None,
                      total_offers=len(offers), returned=len(rows), partial=bool(skipped),
                      skipped_offers=skipped, skipped_count=len(skipped), paging_complete=True, latest_data=None, note=NOTE)


def fetch_page(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"www.daleysfruit.com.au"}, timeout=15, max_bytes=4_000_000,
                                         expect_json=False)
    if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Unexpected plant redirect")
    return body.decode("utf-8", "replace")


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("code", help="Daleys /buy/ product URL or .htm filename")
    parser.add_argument("--json", action="store_true")
    url = ROOT
    retry = None

    def metadata():
        return provenance(url, "Daleys Fruit Tree Nursery", licence="See Daleys terms and conditions")

    try:
        slug = parser.parse_args(argv).code.removeprefix(ROOT)
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,180}[.]htm", slug):
            raise InputError("Supply the exact Daleys /buy/ product link or .htm filename")
        url += slug
        page = fetch_page(url)
        rows, info = parse(page, url, datetime.now(ZoneInfo("Australia/Sydney")).date())
        doc = result_envelope(rows, dict(metadata(), **info))
        code = 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        retry = exc.retry_after
        if isinstance(exc, nzfetch.Blocked):
            code, message = 4, f"network error: blocked, try a home connection: {exc}"
        elif exc.status == 404 and not exc.limited:
            code, message = 2, "Plant not found (HTTP 404)"
        elif isinstance(exc, (nzfetch.UnexpectedReply, nzfetch.ResponseTooLarge)):
            code, message = 6, f"Unexpected response: {exc}"
        else:
            code, message = 5, f"network error: {exc}"
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError) as exc:
        code, message = 6, f"Cannot verify Daleys product: {exc}"
    if code:
        doc = error_envelope(code, message, metadata(), retry_after=retry)
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif code:
        print(f"Error: {message} ({url})", file=sys.stderr)
    else:
        meta = doc["meta"]
        print(f"{url} • {meta['retrieved_at']} • {NOTE}")
        print(f"{meta['plant']} • {len(rows)} offers • Quarantine areas: {meta['quarantine_areas'] or 'unknown'}")
        if meta["max_height_in_ground"]:
            print("Max height in the ground with good conditions:", meta["max_height_in_ground"])
        if meta["partial"]:
            print("Partial listing. Skipped", meta["skipped_count"], "of", meta["total_offers"], "offers")
            for item in meta["skipped_offers"]:
                print("Unverified column", item["column"], "SKU", item["sku"])
        for r in rows:
            print(f"{r['sku']} • {r['pot_volume'] or 'pot size unknown'} • {r['height'] or 'height unknown'} • "
                  f"{r['propagation'] or 'propagation unknown'} • {r['availability']}")
            print(f"  AUD {r['price_aud']} • {r['special'] or 'no special shown'} • "
                  f"price valid until {r['price_valid_until']}")
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
