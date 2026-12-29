#!/usr/bin/env python3
"""Read Gearshop NZ product suggestions and individual product variants."""
import argparse
from datetime import datetime
from decimal import Decimal
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch
from provenance import provenance, result_envelope, error_envelope

HOST = "www.gearshop.co.nz"
BASE = "https://" + HOST
PRODUCT = BASE + "/products/"
HANDLE = re.compile(r"[a-z0-9][a-z0-9_-]{0,254}")
LIMIT = 10
NOTE = ("NZD storefront prices. Availability flags are online listings only. "
        "Stock counts, fulfilment and price update times unknown.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def text(value):
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError("Missing or unreadable product text")
    return value.strip()


def available(row):
    if type(row["available"]) is not bool:
        raise ValueError("Unknown availability flag")
    return row["available"]


def cents(value):
    if type(value) is not int or value < 0:
        raise ValueError("Expected integer cents")
    return f"{value // 100}.{value % 100:02d}"


def suggestions(data):
    products = data["resources"]["results"]["products"]
    if not products and data != {"resources": {"results": {"products": []}}}:
        raise ValueError("The empty suggestion list came with something else")
    if not isinstance(products, list) or len(products) > LIMIT:
        raise ValueError("Changed suggestion list")
    rows = []
    for product in products:
        handle = text(product["handle"])
        low, high = product["price_min"], product["price_max"]
        if (not HANDLE.fullmatch(handle)
                or not all(re.fullmatch(r"[0-9]+\.[0-9]{2}", v) for v in (low, high))
                or Decimal(low) > Decimal(high)):
            raise ValueError("Invalid handle or price range")
        rows.append(dict(title=text(product["title"]), handle=handle, url=PRODUCT + handle,
                         min_nzd=low, max_nzd=high, available=available(product)))
    if len({r["handle"] for r in rows}) != len(rows):
        raise ValueError("Duplicate suggestions")
    return rows


def variants(data, handle):
    if data["handle"] != handle:
        raise ValueError("Wrong product returned")
    title = text(data["title"])
    published = text(data["published_at"])
    if datetime.fromisoformat(published.replace("Z", "+00:00")).tzinfo is None:
        raise ValueError("Missing publication time zone")
    options = data["options"]
    items = data["variants"]
    if (not isinstance(options, list) or not 1 <= len(options) <= 3
            or not isinstance(items, list) or not items or len(items) >= 250):
        raise ValueError("Missing or possibly truncated options or variants")
    names = [text(opt["name"]) for opt in options]
    if len(set(names)) != len(names):
        raise ValueError("Duplicate option name")
    rows = []
    for item in items:
        ident = item["id"]
        values = item["options"]
        if (type(ident) is not int or ident <= 0 or not isinstance(values, list)
                or len(values) != len(names)):
            raise ValueError("Invalid variant identity or options")
        sku = item.get("sku")
        compare = item["compare_at_price"]
        rows.append(dict(title=title, variant=text(item["title"]), sku=None if sku in (None, "") else text(sku),
                         options=dict(zip(names, map(text, values))), price_nzd=cents(item["price"]),
                         compare_at_nzd=cents(compare) if compare is not None else None,
                         available=available(item), url=PRODUCT + handle + "?variant=" + str(ident)))
    for index, option in enumerate(options, 1):
        if (option["position"] != index or not isinstance(option["values"], list)
                or set(option["values"]) != {r["options"][names[index - 1]] for r in rows}):
            raise ValueError("Incomplete option values")
    amounts = [i["price"] for i in items]
    if (len({r["url"] for r in rows}) != len(rows)
            or (min(amounts), max(amounts)) != (data["price_min"], data["price_max"])
            or available(data) != any(r["available"] for r in rows)):
        raise ValueError("Product summary and variants disagree")
    return rows, published


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="action", required=True)
    find = commands.add_parser("suggest", help="up to ten product suggestions")
    find.add_argument("keywords")
    product = commands.add_parser("variants", help="listed sizes, prices and availability")
    product.add_argument("handle", help="handle from suggest")
    for command in (find, product):
        command.add_argument("--json", action="store_true")
    url = BASE + "/"

    def meta():
        return provenance(url, "Gearshop NZ")

    try:
        args = parser.parse_args(argv)
        if args.action == "suggest":
            query = args.keywords.strip()
            if not query or not any(c.isalnum() for c in query) or len(query) > 150:
                raise Invalid("Supply product keywords up to 150 characters")
            url = BASE + "/search/suggest.json?" + urlencode({
                "q": query, "resources[type]": "product", "resources[limit]": LIMIT})
        else:
            if not HANDLE.fullmatch(args.handle):
                raise Invalid("Use the product handle from suggest")
            url = PRODUCT + args.handle + ".js"
        data = empty_page.no_error(nzfetch.fetch_json(url, allowed_hosts=[HOST], max_bytes=2_000_000, timeout=15, same_page=True))
        if args.action == "suggest":
            rows = suggestions(data)
            info = dict(meta(), total=None, returned=len(rows), paging_complete=False,
                        note="Suggestions only. Range includes variants that may be unavailable. " + NOTE)
        else:
            rows, published = variants(data, args.handle)
            info = dict(meta(), total=len(rows), returned=len(rows), paging_complete=True,
                        product_published_at=published, note=NOTE)
        if not rows:
            info["note"] += " No suggestions listed for these keywords. Whether the shop sells a match is unknown."
        return result_envelope(rows, info)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if isinstance(exc, nzfetch.UnexpectedReply):
            code = 2 if "HTTP 404" in str(exc) and args.action == "variants" else 6
        return error_envelope(code, str(exc), meta(), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Could not verify Gearshop response ({exc})", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print("Gearshop NZ", info["returned"], "of", info["total"] or "unknown total")
        print(info["note"])
        if info.get("product_published_at"):
            print("Product published", info["product_published_at"])
        for r in data["results"]:
            print(r["title"], "• listed available" if r["available"] else "• listed unavailable")
            if "handle" in r:
                print(r["handle"], "NZD", r["min_nzd"], "to", r["max_nzd"])
            else:
                print(r["variant"], "SKU", r["sku"] or "unknown", "NZD", r["price_nzd"])
                if r["compare_at_nzd"]:
                    print("Compare at NZD", r["compare_at_nzd"])
            print(r["url"])
        print(info["source_url"], "retrieved", info["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
