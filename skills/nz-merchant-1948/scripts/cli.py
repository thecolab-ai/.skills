#!/usr/bin/env python3
"""Find Merchant 1948 NZ shoes and inspect the storefront's size selector."""
import argparse
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlencode

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch

HOST = "www.merchant1948.co.nz"
BASE = "https://" + HOST
HANDLE = re.compile(r"[a-z0-9][a-z0-9_-]{0,199}")
NOTE = ("Product page price before any further checkout offers. Size buttons and online "
        "availability only. Store stock and update times unknown. Fit labels are the retailer's.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def suggestions(data):
    if "error" in data or "errors" in data:
        raise ValueError("Search reported an error")
    items = data["resources"]["results"]["products"]
    if not isinstance(items, list) or len(items) > 5:
        raise ValueError("Unexpected suggestions")
    if not items and data != {"resources": {"results": {"products": []}}}:
        raise ValueError("The empty suggestion list came with something else")
    rows = []
    for item in items:
        handle, title = item["handle"], item["title"]
        if not HANDLE.fullmatch(handle) or not title.strip():
            raise ValueError("Invalid product suggestion")
        rows.append(dict(title=title.strip(), handle=handle, url=BASE + "/products/" + handle))
    if len({r["handle"] for r in rows}) != len(rows):
        raise ValueError("Duplicate suggestions")
    return rows


def text(value):
    return " ".join(html.unescape(value).split())


def sizes(block, group):
    controls, = re.findall(r"<variant-selects\b[^>]*>(.*?)</variant-selects>", block, re.S)
    pills = re.findall(r'<input\s+type="radio"([^>]+)>\s*<label\s+([^>]+)>', controls)
    variants = group["hasVariant"]
    if (not pills or len(pills) != len(variants) or len(pills) != controls.count('class="merchant-size-pill"')):
        raise ValueError("Incomplete size selector")
    rows = []
    for (attributes, label), item in zip(pills, variants):
        size, = re.findall(r'name="Size-1\s*"\s+value="([^"]+)"', attributes)
        eu, = re.findall(r'data-merchant-size-eu="([^"]+)"', label)
        offer = item["offers"]
        available = not re.search(r'\bdisabled\b', attributes)
        expected = "InStock" if available else "OutOfStock"
        if (size != eu or item["name"] != group["name"] + " - " + size
                or offer["priceCurrency"] != "NZD" or offer["availability"] != "http://schema.org/" + expected):
            raise ValueError("Size or availability mismatch")
        rows.append(dict(size_eu=size, online_available=available))
    if len({r["size_eu"] for r in rows}) != len(rows):
        raise ValueError("Duplicate sizes")
    return rows


def shoe(page, url):
    if "</html>" not in page or "\ufffd" in page or f'<link rel="canonical" href="{url}">' not in page:
        raise ValueError("Incomplete or redirected listing")
    prefix = '<h1 class="product__title h3">'
    if prefix not in page or 'name="Size-1' not in page:
        raise ValueError("Expected a shoe page with EU size buttons. Check the handle.")
    _, detail = page.split(prefix)
    block, _ = detail.split("</product-info>", 1)
    title = text(block.split("</h1>", 1)[0])
    groups = [empty_page.no_error(json.loads(raw)) for raw in re.findall(
        r'<script type="application/ld\+json">(.*?)</script>', page, re.S) if '"hasVariant"' in raw]
    if not groups:
        raise ValueError("Missing size data")
    group = groups[0]
    if (group["@type"] != "ProductGroup" or not title or group["name"] != title or group["url"] != url
            or any(copy != group for copy in groups)):
        raise ValueError("Inconsistent variant data")
    # Exclude recommendations and quick views. Structured offers may omit an applied discount.
    _, prices = block.split('class="product__block product__block--price"')
    prices, _ = prices.split('class="f-price__unit-wrapper hidden"', 1)
    price, = re.findall(r'class="f-price-item f-price-item--regular">\s*\$([\d,]+\.\d\d) NZD\s*</span>', prices)
    if "f-price--on-sale" in prices:
        sale, = re.findall(r'class="f-price-item f-price-item--sale[^"]*">\s*\$([\d,]+\.\d\d) NZD\s*</span>', prices)
        if sale != price:
            raise ValueError("Ambiguous display price")
    colour, = re.findall(r'<span data-selected-swatch-value="[^"]+">([^<]+)</span>', block)
    fit = re.findall(r'>Fit: <strong>([^<]+)</strong>', block)
    width = re.findall(r'>Width: <strong>([^<]+)</strong>', block)
    offers = re.findall(r'<div class="m1948-boxing-details">(.*?)</div>', block, re.S)
    promo = text(re.sub("<[^>]+>", " ", offers[0])) if len(offers) == 1 else None
    return dict(title=title, colour=text(colour), displayed_nzd=price.replace(",", ""),
                promotion=promo, fit=text(fit[0]) if len(fit) == 1 else None,
                width=text(width[0]) if len(width) == 1 else None, sizes=sizes(block, group))


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, argument in (("search", "keyword"), ("shoe", "handle")):
        command = commands.add_parser(name, allow_abbrev=False)
        command.add_argument(argument)
        command.add_argument("--json", action="store_true")
    url = BASE + "/"

    def meta():
        return provenance(url, "Merchant 1948", licence="Copyright Merchant 1948. No open licence identified.")

    try:
        args = parser.parse_args(argv)
        if args.command == "search":
            keyword = args.keyword.strip()
            if not 1 <= len(keyword) <= 100:
                raise Invalid("Supply a keyword of 1–100 characters")
            url = BASE + "/search/suggest.json?" + urlencode({
                "q": keyword, "resources[type]": "product", "resources[limit]": 5})
            rows = suggestions(empty_page.no_error(nzfetch.fetch_json(url, allowed_hosts=[HOST], timeout=12, max_bytes=200_000, same_page=True)))
            info = dict(meta(), total=None, paging_complete=False,
                        note="Up to five product suggestions only. No catalogue total or update date.")
        else:
            if not HANDLE.fullmatch(args.handle):
                raise Invalid("Supply a shoe handle from search")
            url = BASE + "/products/" + args.handle
            page = nzfetch.fetch_text(url, allowed_hosts=[HOST], timeout=15, max_bytes=3_000_000, same_page=True)
            rows = [shoe(page, url)]
            info = dict(meta(), total=1, paging_complete=True, note=NOTE)
        if not rows:
            info["note"] += " No suggestions listed for these keywords."
        return result_envelope(rows, dict(info, returned=len(rows)))
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), meta(), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Could not verify Merchant 1948 listing ({exc})", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print(info["returned"], "returned.", info["note"])
        for row in data["results"]:
            if "handle" in row:
                print(row["title"], row["handle"], row["url"], sep=" • ")
                continue
            print(row["title"], row["colour"], "NZD", row["displayed_nzd"])
            if row["promotion"]:
                print(row["promotion"])
            print("Fit", row["fit"] or "unknown", "• Width", row["width"] or "unknown")
            for size in row["sizes"]:
                print("EU", size["size_eu"], "available" if size["online_available"] else "unavailable")
        print(info["source_url"], "retrieved", info["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
