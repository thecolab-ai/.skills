#!/usr/bin/env python3
"""Read Auckland Camera Centre used camera links or one used product."""
import argparse
import unicodedata
from collections import Counter
import html
import json
from pathlib import Path
import re
import sys
from datetime import date, datetime

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nztime
import empty_page  # noqa: E402
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "aucklandcamera.co.nz"
BASE = "https://" + HOST + "/"
INDEX = BASE + "product-category/second-hand-dept/used-cameras/"
PRODUCT = BASE + "product/"
SLUG = "used-[a-z0-9-]+"


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def directory(page):
    empty_page.whole_list(page)
    cards = re.findall(r'<li class="product-wrap">(.*?)</li>', page, re.S)
    title = 'class="woocommerce-loop-product__title"'
    if not re.search("product-wrap|woocommerce-loop-product|page-numbers|woocommerce-pagination", page):
        empty_page.check(page, region="main", notice="No products were found matching your selection.",
                         damage=("</label> not opened in <p>",))
        return [], []
    if (not cards or page.count(title) != sum(card.count(title) for card in cards)
            or page.count('class="product-wrap"') != len(cards)
            or 'class="page-numbers' in page or "woocommerce-pagination" in page):
        raise ValueError("unverified or paginated camera category")
    candidates = {}
    skipped = []
    for position, card in enumerate(cards, 1):
        skus = re.findall(r'data-product_sku="([A-Za-z0-9-]+)"', card)
        links = re.findall(r'<h3 class="woocommerce-loop-product__title"><a href="' +
                           re.escape(PRODUCT) + r'(' + SLUG + r')/">(.*?)</a></h3>', card, re.S)
        if (len(skus) != 1 or len(links) != 1 or card.count(title) != 1
                or not clean(links[0][1]).startswith("USED ")):
            skipped.append(position)
            continue
        slug, name = links[0]
        candidates[position] = dict(sku=skus[0], slug=slug, title=clean(name), url=PRODUCT + slug + "/")
    # Neither card can be identified reliably when two share a SKU or link.
    skus = Counter(row["sku"] for row in candidates.values())
    slugs = Counter(row["slug"] for row in candidates.values())
    rows = []
    for position, row in candidates.items():
        if skus[row["sku"]] > 1 or slugs[row["slug"]] > 1:
            skipped.append(position)
        else:
            rows.append(row)
    return rows, sorted(skipped)


def detail(page, slug, today):
    url = PRODUCT + slug + "/"
    nodes = []
    for raw in re.findall(r'<script type="application/ld\+json"[^>]*>(.*?)</script>', page, re.S):
        nodes.extend(empty_page.no_error(json.loads(raw)).get("@graph", []))
    product, = [v for v in nodes if v["@type"] == "Product"]
    site, = [v for v in nodes if v["@type"] == "WebPage"]
    modified = datetime.fromisoformat(site["dateModified"].replace("Z", "+00:00"))
    sku, = re.findall(r'<span class="sku">\s*([A-Za-z0-9-]+)\s*</span>', page)
    offer, = product["offers"]
    spec, = offer["priceSpecification"]
    if (modified.utcoffset() is None or modified.date() > today or product["url"] != url or site["url"] != url
            or sku != product["sku"] or not product["name"].startswith("USED ") or offer["url"] != url
            or spec["priceCurrency"] != "NZD" or spec["valueAddedTaxIncluded"] is not True
            or spec["validThrough"] != offer["priceValidUntil"] or date.fromisoformat(spec["validThrough"]) < today):
        raise ValueError("unverified item or expired offer")
    description, = re.findall(r'<div class="woocommerce-product-details__short-description">(.*?)'
                               r'<div class="acc-used-product-notice"', page, re.S)
    lines = [clean(v) for v in re.findall(r"<li>(.*?)</li>", description, re.S)]
    if not lines or not all(lines) or " ".join(lines) != clean(description):
        raise ValueError("missing or changed seller notes")
    price, = re.findall(r'<p class="price">(.*?)</p>', page, re.S)
    amount = spec["price"]
    if (not re.fullmatch(r"[0-9]+\.[0-9]{2}", amount)
            or clean(price).replace(",", "").replace(" ", "") != "$" + amount):
        raise ValueError("price mismatch")
    stock = {"https://schema.org/InStock": "In Stock", "https://schema.org/OutOfStock": "Out of Stock"}
    label = stock[offer["availability"]]
    block = page.split('class="acc-used-product-notice"', 1)[1].split('<p class="price">', 1)[0]
    labels = re.findall(r'<span class="(?:in|out-of)-stock-label"([^>]*)>(.*?)</span>', block, re.S)
    # Only accept the plain text label. Removing nested markup can revive withdrawn stock.
    if (len(labels) != 1 or "<" in labels[0][1] or clean(labels[0][1]).casefold() != label.casefold()
            or re.search(r"hidden|line-through|display\s*:\s*none", labels[0][0], re.I)):
        raise ValueError("unverified stock label")
    result = dict(sku=sku, title=product["name"], url=url, price_nzd_incl_gst=amount, stock=label,
                  seller_text=lines, page_modified=site["dateModified"], price_valid_until=spec["validThrough"])
    for key in ("Condition", "Shutter Count", "Warranty", "Includes"):
        values = [line.partition(":")[2].strip() for line in lines if line.lower().startswith(key.lower() + ":")]
        result[key.lower().replace(" ", "_")] = values[0] if len(values) == 1 and values[0] else None
    return result


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("command", choices=["find", "item"])
    parser.add_argument("text", help="title or SKU fragment for find, exact slug for item")
    parser.add_argument("--json", action="store_true")
    url = INDEX
    skipped = []

    def meta():
        return provenance(url, "Auckland Camera Centre", licence="Copyright Auckland Camera Centre. All rights reserved.")

    try:
        args = parser.parse_args(argv)
        term = args.text.strip().casefold()
        if not plain(term) or (args.command == "item" and not re.fullmatch(SLUG, term)):
            raise InputError("Supply title or SKU text for find, or a used product slug for item")
        if args.command == "item":
            url = PRODUCT + term + "/"
        page = nzfetch.fetch_text(url, allowed_hosts=[HOST], timeout=15, max_bytes=1_500_000, same_page=True)
        if "</html>" not in page or f'<link rel="canonical" href="{url}"' not in page:
            raise ValueError("wrong or incomplete page")
        if args.command == "find":
            rows, skipped = directory(page)
            matches = [r for r in rows if plain(term) in plain(r["title"]) or term in r["sku"].casefold()]
            note = "Undated category page only. Check each SKU separately via item."
            if skipped:
                note += f" Partial search. Skipped {len(skipped)} unverified cards at positions {skipped}."
            elif not rows:
                note += " No used cameras listed. Stock elsewhere unknown."
            elif not matches:
                raise InputError("No matching used camera listing on category page")
        else:
            rows = matches = [detail(page, term, nztime.now().date())]
            note = ("Online listing only. Stock and price can change. Seller text is unverified. "
                    "Missing labels are unknown. Excludes airport pricing.")
        info = dict(meta(), total=len(rows) + len(skipped), returned=len(matches), paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped_positions=skipped, note=note)
        if skipped and not matches:
            return error_envelope(6, "Cannot rule out a match. " + note, info)
        return result_envelope(matches, info)
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        if args.command == "item" and exc.status == 404 and not exc.limited:
            return error_envelope(2, "Used item not found. Try find for current listings.", meta())
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), meta(), retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, AttributeError, IndexError) as exc:
        return error_envelope(6, f"Could not verify used listing ({exc})", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print(info["returned"], "of", info["total"], "•", info["note"])
        for row in data["results"]:
            print(row["sku"], row["title"], row["url"])
            if "slug" in row:
                print(" ", row["slug"])
            else:
                print("  NZD", row["price_nzd_incl_gst"], "incl GST •", row["stock"])
                print("  Page modified", row["page_modified"], "• offer valid until", row["price_valid_until"])
                for line in row["seller_text"]:
                    print("  >", line)
        print(info["source_url"], "retrieved", info["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
