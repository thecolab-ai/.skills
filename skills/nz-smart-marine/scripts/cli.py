#!/usr/bin/env python3
"""Read the Store Availability panel for a Smart Marine NZ product URL."""
import unicodedata
import argparse
import html
import json
from pathlib import Path
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page
import nzfetch

HOST = "www.smartmarine.co.nz"
BASE = "https://" + HOST
PRODUCT = re.compile(re.escape(BASE) + r"/product/([1-9][0-9]{0,9})/[a-zA-Z0-9_-]{1,250}")
NOTE = ("Store labels by variation. No quantities or update time. Availability can change. "
        "Missing stores are unknown. SKU refers to the product page.")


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


def label(value):
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError("Unreadable label")
    return " ".join(value.split())


def visible_branches(choices):
    rows, skipped = [], []
    names = set()
    for pos, option in enumerate(choices, 1):
        variant = f"variation {pos}"
        try:
            variant = label(option["name"])
            branches = option["branchAvailability"]
            if not isinstance(branches, list) or not branches or variant in names:
                raise ValueError("Missing or repeated choice")
            names.add(variant)
        except (KeyError, TypeError, ValueError):
            skipped.append(variant)
            continue
        seen = set()
        for index, branch in enumerate(branches, 1):
            store = f"store {index}"
            try:
                store = label(branch["name"])
                if "Warehouse" in store:
                    continue
                low, stock = branch["lowStock"], branch["inStock"]
                if type(low) is not bool or type(stock) is not bool or store in seen:
                    raise ValueError("Unknown or repeated availability")
                seen.add(store)
                state = "Low Stock" if low else "In Stock" if stock else "Out of Stock"
                rows.append(dict(variation=variant, store=store, availability=state))
            except (KeyError, TypeError, ValueError):
                skipped.append(f"{variant} / {store}")
        if not seen and all(isinstance(b, dict) and "Warehouse" in str(b.get("name")) for b in branches):
            skipped.append(variant)
    if not rows:
        raise ValueError("No verifiable store labels")
    return rows, skipped


def parse(page, url):
    if "</html>" not in page or f'<link rel="canonical" href="{url}"' not in page:
        raise ValueError("Incomplete or redirected product page")
    # Only reproduce the store panel's public choices and branch labels.
    for marker in ('v-if="!product.package"', 'v-for="item in product.options"',
                   'v-for="b in selectedOption.branchAvailability"', "!b.name.includes('Warehouse')",
                   'v-if="b.lowStock === true"', 'v-else-if="b.inStock === true"'):
        if marker not in page:
            raise ValueError("Store Availability panel changed")
    marker, = re.finditer(r"var productData\s*=\s*", page)
    product, _ = json.JSONDecoder().raw_decode(page, marker.end())
    empty_page.no_error(product)
    if product["package"] is True:
        raise Invalid("No public branch panel for this package")
    sku, = re.findall(r'<span itemprop="sku">([^<]+)</span>', page)
    if (product["id"] != int(PRODUCT.fullmatch(url)[1]) or product["package"] is not False
            or label(html.unescape(sku)) != product["n2DSProductCode"]):
        raise ValueError("Different product or SKU")
    options = product["options"]
    if not isinstance(options, list) or not options:
        raise ValueError("No option data")
    rows, skipped = visible_branches(options)
    return rows, dict(title=label(product["name"]), sku=label(sku), variations=len(options),
                      total=len(rows), partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                      paging_complete=True, note=NOTE)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("url", help="Canonical https://www.smartmarine.co.nz/product/... link")
    parser.add_argument("--store", help="Exact branch name, case insensitive")
    parser.add_argument("--json", action="store_true")
    url = BASE + "/"

    def meta():
        return provenance(url, "Smart Marine", licence="Copyright Smart Marine. All rights reserved.")

    try:
        args = parser.parse_args(argv)
        if not PRODUCT.fullmatch(args.url) or (args.store is not None and not plain(args.store)):
            raise Invalid("Supply the full Smart Marine product URL without query parameters and a nonblank store if filtering")
        url = args.url
        page = nzfetch.fetch_text(url, allowed_hosts=[HOST], timeout=15, max_bytes=2_000_000, same_page=True)
        rows, info = parse(page, url)
        if args.store:
            rows = [r for r in rows if plain(r["store"]) == plain(label(args.store))]
            if not rows and info["partial"]:
                raise ValueError("no verified match for this branch and some store labels are unreadable")
            if not rows:
                raise Invalid("No verified match for this branch. Stock unknown. Omit --store to see listed branches.")
        return result_envelope(rows, dict(meta(), **info, returned=len(rows)))
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if isinstance(exc, nzfetch.UnexpectedReply):
            code = 2 if exc.status == 404 else 6
        return error_envelope(code, str(exc), meta(), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Could not verify Smart Marine stock ({exc})", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print("Smart Marine •", info["title"], "• SKU", info["sku"])
        print(info["returned"], "of", info["total"], "verified labels.", NOTE)
        if info["partial"]:
            print("Partial. Skipped", info["skipped_count"], "•", " • ".join(info["skipped"]))
        for row in data["results"]:
            print(row["variation"], row["store"], row["availability"], sep=" • ")
        print(info["source_url"], "retrieved", info["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
