#!/usr/bin/env python3
"""Find Coffee Supreme NZ bags with both Grind and Weight options."""
import unicodedata
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "coffeesupreme.com"
BASE = "https://" + HOST
SOURCE = BASE + "/collections/coffee"
NOTE = ("NZD per bag, one-time price. Product publication date only, price update unknown. "
        "Online variant flag only. No cafe stock, shipping or subscription discounts.")

NONE_LISTED = " The shop shows no products in this collection. Stock is unknown."


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


# Faults in the shop's own header and price tables, seen on every collection page.
SHOP_DAMAGE = ("<span> not closed before </a> in <a>", "<span> not closed before </a> in <span>",
               *("<th> outside its table in <thead>",) * 10)


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def parse(page):
    if ('</html>' not in page or '\ufffd' in page or
            re.findall(r'Shopify\.currency = (.*?);', page) != ['{"active":"NZD","rate":"1.0"}']):
        raise ValueError("Incomplete page or unexpected currency")
    main, = re.findall(r'<main\b[^>]*>(.*?)</main>', page, re.S)
    if re.search(r'[?&]page=|>\s*Load more', page, re.I):
        raise ValueError("Unexpected pagination")
    empty_page.whole_list(page)
    links = {node.get("href").strip().removeprefix("/products/")
             for node in empty_page.read(main).find("a[href]")
             if node.get("href").strip().startswith("/products/")}
    labels = {}
    for text, value in re.findall(r'data-variant-name="([^"]*)"[^>]*value="(\d+)"', main):
        if int(value) in labels:
            raise ValueError("Duplicate variant option")
        labels[int(value)] = html.unescape(text)
    seen, used, rows = set(), set(), []
    for match in re.finditer(r"window\.productData\['(\d+)'\] = ", main):
        product, end = json.JSONDecoder().raw_decode(main, match.end())
        empty_page.no_error(product)
        handle = product["handle"]
        if (main[end:end+1] != ";" or str(product["id"]) != match[1] or handle in seen
                or not re.fullmatch(r"[a-z0-9-]+", handle)):
            raise ValueError("Ambiguous collection item")
        seen.add(handle)
        options = product["options"]
        if options != ["Grind", "Weight"]:
            if options not in (["Size"], ["Grind", "Label"], ["Weight"], ["Option 1", "Option 2", "Option 3"]):
                raise ValueError("Unrecognised bag options")
            continue
        name, variants = product["title"], product["variants"]
        published = datetime.fromisoformat(product["published_at"])
        if (not name.strip() or product["type"] != "Coffee" or not variants
                or not published.tzinfo or published > datetime.now(published.tzinfo)):
            raise ValueError("Missing or invalid bag details")
        prices, combinations = [], set()
        for v in variants:
            grind, weight = v["options"]
            cents, available, vid = v["price"], v["available"], v["id"]
            if (not grind.strip() or not re.fullmatch(r"\d+(?:\.\d+)?k?g", weight)
                    or (grind, weight) in combinations or type(vid) is not int or vid in used
                    or labels.get(vid) != v["title"] or v["title"] != f"{grind} / {weight}"
                    or type(cents) is not int or cents <= 0 or type(available) is not bool
                    or v["requires_selling_plan"] is not False):
                raise ValueError("Cannot verify variant, price or availability")
            combinations.add((grind, weight))
            prices.append(cents)
            used.add(vid)
            rows.append(dict(coffee=name, grind=grind, weight=weight, available=available,
                             price_nzd=f"{cents // 100}.{cents % 100:02d}",
                             published_at=product["published_at"], url=f"{BASE}/products/{handle}?variant={vid}"))
        if min(prices) != product["price_min"] or max(prices) != product["price_max"]:
            raise ValueError("Variant prices disagree with product range")
    if not seen and not links and not labels:
        # The menu of coffee types and a script's blank product card are always in the main part.
        empty_page.check(page, region="main", notice="No products found", damage=SHOP_DAMAGE,
                         beside=("div.collection-headings", "div.filtered-products"), aside=("We eat it for breakfast",))
        return rows
    if not seen or links != seen or any(re.search(r" / \d+(?:\.\d+)?k?g$", s)
                                        for i, s in labels.items() if i not in used):
        raise ValueError("Incomplete or changed collection")
    if not rows:
        raise ValueError("The collection lists products, but none as a bag with a grind and weight")
    return rows


def fetch():
    return parse(nzfetch.fetch_text(SOURCE, allowed_hosts={HOST}, timeout=15, max_bytes=4_000_000, same_page=True))


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--coffee", help="part of product title")
    parser.add_argument("--grind", help="exact grind option, e.g. Whole Beans")
    parser.add_argument("--weight", help="exact bag size, e.g. 250g")
    parser.add_argument("--json", action="store_true")

    def meta():
        return provenance(SOURCE, "Coffee Supreme")

    try:
        args = parser.parse_args(argv)
        filters = {}
        for key in ("coffee", "grind", "weight"):
            value = getattr(args, key)
            if value is not None:
                if not plain(value):
                    raise InputError("Supply a non-empty " + key)
                filters[key] = plain(value)
        all_rows = fetch()
        rows = [r for r in all_rows if all(term in plain(r[k]) if k == "coffee"
                                           else term == plain(r[k]) for k, term in filters.items())]
        if all_rows and not rows:
            raise InputError("No matching coffee bag. Check product, grind and weight.")
        return result_envelope(rows, dict(meta(), total=len(rows), listed=len(all_rows), paging_complete=True,
                                          latest_data=None, currency="NZD",
                                          note=NOTE if all_rows else NOTE + NONE_LISTED))
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              meta(), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
        return error_envelope(6, f"Cannot verify Coffee Supreme collection: {exc}", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], SOURCE, file=sys.stderr)
    else:
        info = data["meta"]
        print(f"Coffee Supreme NZ | {info['total']} of {info['listed']} Grind / Weight variants")
        print(info["note"])
        for row in data["results"]:
            print(row["coffee"], row["grind"], row["weight"], "NZD " + row["price_nzd"],
                  "available=" + str(row["available"]), "published " + row["published_at"], row["url"], sep=" | ")
        print(SOURCE, "retrieved", info["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
