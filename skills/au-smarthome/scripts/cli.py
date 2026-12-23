#!/usr/bin/env python3
"""Check Australian SmartHome product prices and advertised stock by URL, including device colour, size and model options. No installation advice, stock guarantees or checkout totals."""
import argparse
import html
import json
import re
import sys
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

from datetime import date, datetime
from zoneinfo import ZoneInfo

ROOT = "https://www.smarthome.com.au/product/"
NOTE = ("Undated listing. Displayed prices exclude delivery. Option messages may disagree with parent "
        "metadata. Stock now unknown. Bundle starting prices exclude optional extras.")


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


def amount(value):
    require(re.fullmatch(r"\d+(?:\.\d{1,2})?", str(value)) and float(value) > 0, "Invalid price")
    return f"{float(value):.2f}"


def option_rows(page):
    table = json.loads(html.unescape(one(r'data-product_variations="([^"]+)"', page)))
    require(isinstance(table, list) and table, "Missing option data")
    labels = {}
    for key, block in re.findall(r'<select [^>]*name="(attribute_[^"]+)"[^>]*>(.*?)</select>', page, re.S):
        require(key not in labels, "Repeated option selector")
        labels[key] = {k: plain(v) for k, v in re.findall(r'<option value="([^"]+)"[^>]*>(.*?)</option>', block)}
    require(labels, "Missing option labels")
    rows, seen = [], set()
    for item in table:
        attrs = item["attributes"]
        require(isinstance(attrs, dict) and set(attrs) == set(labels) and item["variation_is_visible"] is True
                and item["variation_is_active"] is True, "Changed or inactive option")
        options = {k: labels[k][v] for k, v in attrs.items()}
        combination = tuple(sorted(attrs.items()))
        require(all(options.values()) and combination not in seen, "Unclear options")
        seen.add(combination)
        sku = item["sku"]
        raw = item["availability_html"]
        message = plain(raw) or None
        require(isinstance(sku, str) and sku.strip(), "Missing option SKU")
        require(item["backorders_allowed"] is False and
                ((item["is_in_stock"] is True and (raw == "" or (message and "in stock" in message.lower())))
                 or (item["is_in_stock"] is False and message == "Out of stock")),
                "Cannot verify option stock")
        rows.append(dict(sku=sku, options=options, price=amount(item["display_price"]),
                         regular_price=amount(item["display_regular_price"]), stock_message=message))
    return rows


def parse(page, url):
    require("</html>" in page and one(r'<link rel="canonical" href="([^"]+)"', page) == url,
            "Incomplete or different product page")
    kind = one(r'<div id="product-\d+" class="single-product-page [^"]*?product-type-([^ "]+)', page)
    name = plain(one(r"<h1\b[^>]*>(.*?)</h1>", page))
    sku = plain(one(r'<span class="sku">(.*?)</span>', page))
    products = []
    for script in re.findall(r'<script type="application/ld\+json"[^>]*>(.*?)</script>', page, re.S):
        obj = json.loads(script)
        if isinstance(obj, dict):
            products.extend(x for x in obj.get("@graph", []) if isinstance(x, dict) and x.get("@type") == "Product")
    item, = products
    offer, = item["offers"]
    require(name and sku and sku == item["sku"] and offer["url"] == url and offer["priceCurrency"] == "AUD",
            "Wrong SKU, URL or currency")
    until = offer.get("priceValidUntil")
    if until is not None:
        require(date.fromisoformat(until) >= datetime.now(ZoneInfo("Australia/Sydney")).date(), "Expired offer")
    require(isinstance(offer["availability"], str), "Missing stock metadata")
    parent_stock = offer["availability"].rsplit("/", 1)[-1]
    require(parent_stock in ("InStock", "OutOfStock", "BackOrder", "PreOrder"), "Unknown stock metadata")
    price = one(r'<p class="price">(.*?)</p>', page)
    shown = [amount(plain(x).replace("$", "").replace(",", "").strip())
             for x in re.findall(r"<bdi>(.*?)</bdi>", price, re.S)]
    sale = re.search(r"<(?:del|ins)\b", price)
    if sale:
        require(len(shown) == 2 and re.search(
            r"<del\b[^>]*>.*?<bdi>.*?</bdi>.*?</del>.*?<ins\b[^>]*>.*?<bdi>.*?</bdi>.*?</ins>",
            price, re.S), "Unverified sale price")
    current = shown[-1:] if sale else shown
    require(current and amount(offer["price"]) in current, "Price mismatch")
    if kind == "variable":
        rows = option_rows(page)
        values = [r["price"] for r in rows]
        require(current[0] == min(values, key=float) and current[-1] == max(values, key=float),
                "Option prices differ from displayed range")
        if sale:
            require(all(r["regular_price"] == shown[0] for r in rows), "Regular price mismatch")
    else:
        require(kind in ("simple", "bundle") and "data-product_variations" not in page,
                "Unknown product layout")
        require(len(current) == 1, "Unverified price range")
        if kind == "bundle":
            require(plain(price).startswith("From:"), "Unverified bundle price")
            stock = None
        else:
            messages = {plain(m) for m in re.findall(r'<p class="stock [^"]+">(.*?)</p>', page, re.S)}
            require(len(messages) == 1 and "" not in messages, "Missing or conflicting stock messages")
            stock = messages.pop()
        rows = [dict(sku=sku, options=None, price=shown[-1], stock_message=stock,
                     regular_price=shown[0] if len(shown) == 2 else None)]
    # Only options flagged in stock can have a blank message. Bundles have no stock claim.
    conflict = kind != "bundle" and any(
        (r["stock_message"] is None or "in stock" in r["stock_message"].lower()) != (parent_stock == "InStock")
        for r in rows)
    return rows, dict(latest_data=None, name=name, parent_sku=sku, product_type=kind, currency="AUD",
                      parent_availability=parent_stock, stock_discrepancy=conflict, parent_price_valid_until=until,
                      total=len(rows), paginated=False, note=NOTE)


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("product", help="SmartHome Australia product URL or slug")
    parser.add_argument("--json", action="store_true")
    url = ROOT
    retry = None

    def metadata():
        return provenance(url, "SmartHome Australia", licence="No open data licence identified.")

    try:
        args = parser.parse_args(argv)
        slug = args.product.removeprefix(ROOT).removesuffix("/")
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,180}", slug):
            raise InputError("Supply the product slug or exact product URL")
        url += slug + "/"
        page = nzfetch.fetch_text(url, allowed_hosts={"www.smarthome.com.au"}, timeout=14, max_bytes=2_000_000)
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
            code, message = 2, "SmartHome listing not found (HTTP 404)"
        elif isinstance(exc, (nzfetch.UnexpectedReply, nzfetch.ResponseTooLarge)):
            code, message = 6, f"Unexpected response: {exc}"
        else:
            code, message = 5, f"network error: {exc}"
    except (ValueError, KeyError, TypeError, RecursionError) as exc:
        code, message = 6, f"Cannot verify SmartHome listing: {exc}"
    if code:
        doc = error_envelope(code, message, metadata(), retry_after=retry)
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif code:
        print(f"Error: {message} ({url})", file=sys.stderr)
    else:
        meta = doc["meta"]
        print(f"{url} • {meta['retrieved_at']} • {NOTE}")
        print(meta["name"], meta["product_type"], meta["total"], "listing(s)")
        print("Parent availability", meta["parent_availability"], "| Price valid until",
              meta["parent_price_valid_until"] or "unknown")
        if meta["stock_discrepancy"]:
            print("Stock messages differ from parent metadata. Availability unknown.")
        for row in rows:
            print(row["sku"], ", ".join((row["options"] or {}).values()),
                  "From AUD" if meta["product_type"] == "bundle" else "AUD", row["price"],
                  "| regular", row["regular_price"] or "unknown", "|", row["stock_message"] or "stock unknown")
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
