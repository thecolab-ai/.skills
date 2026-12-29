#!/usr/bin/env python3
"""Read Australian SunshowerOnline irrigation prices, SKU and stock messages by fitting size, pack or coil from a multi-option product page. No checkout or installation advice."""
import argparse
import html
import json
import re
import sys
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

ROOT = "https://sunshoweronline.com.au/"
NOTE = ("Undated display prices per listed option. Some structured offers differ. Tax basis unconfirmed. "
        "Availability text only. Stock now, delivery and final price unknown.")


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


def one(pattern, text):
    matches = re.findall(pattern, text, re.S)
    require(len(matches) == 1, "Missing or ambiguous product field")
    return matches[0]


def parse(page, url):
    require("</html>" in page and "\ufffd" not in page
            and one(r'<link rel="canonical" href="([^"]+)"', page) == url,
            "Incomplete response or changed URL")
    name = plain(one(r'<h1 [^>]*class="brxe-product-title">(.*?)</h1>', page))
    # Every option repeats the same selection data. Decode just one copy.
    tables = set(re.findall(r'data-product_variations="([^"]+)"', page))
    require(name and len(tables) == 1, "Missing or inconsistent options. Use a multi-option product page")
    options = empty_page.no_error(json.loads(html.unescape(tables.pop())))
    require(isinstance(options, list) and options, "Missing item options")
    selector = {str(x["variation_id"]): x for x in options}
    groups = []
    for script in re.findall(r'<script type="application/ld\+json"[^>]*>(.*?)</script>', page, re.S):
        doc = empty_page.no_error(json.loads(script))
        if isinstance(doc, dict):
            groups.extend(x for x in doc.get("@graph", []) if isinstance(x, dict) and x.get("@type") == "ProductGroup")
    group, = groups
    variants = group["hasVariant"]
    offers = {item["sku"]: item["offers"] for item in variants}
    headers = re.findall(r'<div\s+class="ac"\s+data-variation-id="(\d+)"[^>]*>.*?(<table\b.*?</table>)', page, re.S)
    require(len(headers) == len(options) == len(selector) == len(offers) == len(variants)
            == page.count('class="ac-header__product-description"') == page.count('data-variation-id='),
            "Incomplete or repeated options")
    rows = []
    for ident, block in headers:
        option = selector.pop(ident)
        title = plain(one(r'class="ac-header__product-description">(.*?)</span>', block))
        summary = plain(one(r'class="ac-header__sku">(.*?)</small>', block))
        badge, sep, sku = summary.partition("SKU: ")
        badge = badge.removeprefix("SPECIAL ")
        require(title and sep and sku and sku == option["sku"] and option["variation_is_visible"] is True,
                "Unverified product option")
        offer = offers.pop(sku)
        require(offer["priceCurrency"] == "AUD" and offer["url"] == url + "?ref=" + ident,
                "Changed currency or option link")
        availability = plain(option["availability_html"])
        require(availability and (not badge or badge.strip().lower() == availability.lower()),
                "Missing or inconsistent availability")
        price_block = one(r'class="ac-header__price">(.*?)</td>', block)
        prices = plain(price_block).replace(",", "")
        match = re.fullmatch(r"\$\s*(\d+\.\d\d)(?:\s*\$\s*(\d+\.\d\d))?", prices)
        require(match and bool(match[2]) == ('class="price-line-through"' in price_block),
                "Unrecognised price or discount")
        current, crossed = match.groups()
        require(float(current) > 0 and float(current) == float(option["display_price"]),
                "Page and option prices disagree")
        rows.append(dict(sku=sku, title=title, price=current, crossed_out=crossed,
                         availability=availability, metadata_price_differs=float(current) != float(offer["price"])))
    return rows, dict(latest_data=None, name=name, total=len(rows), currency="AUD", paginated=False, note=NOTE)


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("product", help="Multi-option SunshowerOnline URL or product slug")
    parser.add_argument("--json", action="store_true")
    url = ROOT
    retry = None

    def metadata():
        return provenance(url, "SunshowerOnline", licence="No open data licence identified.")

    try:
        args = parser.parse_args(argv)
        slug = args.product.removeprefix(ROOT).removesuffix("/")
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,180}", slug):
            raise InputError("Supply the product page slug or exact URL without any query")
        url += slug + "/"
        page = nzfetch.fetch_text(url, allowed_hosts={"sunshoweronline.com.au"}, timeout=14, max_bytes=4_500_000, same_page=True)
        rows, info = parse(page, url)
        doc = result_envelope(rows, dict(metadata(), **info))
        code = 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        retry = exc.retry_after
        if isinstance(exc, nzfetch.Blocked):
            code, message = 4, f"network error: blocked: {exc}"
        elif exc.status == 404 and not exc.limited:
            code, message = 2, "SunshowerOnline product not found (HTTP 404)"
        elif isinstance(exc, (nzfetch.UnexpectedReply, nzfetch.ResponseTooLarge)):
            code, message = 6, f"Unexpected response: {exc}"
        else:
            code, message = 5, f"network error: {exc}"
    except (ValueError, KeyError, TypeError, RecursionError) as exc:
        code, message = 6, f"Cannot verify SunshowerOnline product: {exc}"
    if code:
        doc = error_envelope(code, message, metadata(), retry_after=retry)
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif code:
        print(f"Error: {message} ({url})", file=sys.stderr)
    else:
        meta = doc["meta"]
        print(f"{url} • {meta['retrieved_at']} • {NOTE}")
        print(meta["name"], "|", len(rows), "options")
        for r in rows:
            print(r["sku"], r["title"], "AUD " + r["price"], r["availability"],
                  "crossed out " + r["crossed_out"] if r["crossed_out"] else "no crossed-out price",
                  "metadata price differs" if r["metadata_price_differs"] else "metadata price agrees", sep=" | ")
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
