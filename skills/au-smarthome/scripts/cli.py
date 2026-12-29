#!/usr/bin/env python3
"""Check Australian SmartHome product prices and advertised stock by URL, including device colour, size and model options. No installation advice, stock guarantees or checkout totals."""
import argparse
from collections import Counter
from decimal import Decimal
import html
import json
import re
import sys
import unicodedata
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import unstruck_prices, visible_html

from datetime import date, datetime
from zoneinfo import ZoneInfo

# rel can contain several space-separated link types.
NEXT_PAGE = re.compile(r"""(?<![\w-])rel\s*=\s*(?:["'](?:[^"'<>]*\s)?)?next(?=[\s"'/>]|$)""", re.I)

ROOT = "https://www.smarthome.com.au/product/"
NOTE = ("Undated listing. Displayed prices exclude delivery. Option messages may disagree with parent "
        "metadata. Stock now unknown. Bundle starting prices exclude optional extras.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"www.smarthome.com.au"}, timeout=14, max_bytes=2_000_000)
    if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirect changed the requested page")
    return body.decode("utf-8")


def require(value, message):
    if not value:
        raise ValueError(message)


def plain(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def normalise(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def one(pattern, text):
    matches = re.findall(pattern, text, re.S)
    require(len(matches) == 1, "Missing or ambiguous product field")
    return matches[0]


def amount(value):
    raw = str(value)
    require(re.fullmatch(r"[0-9]{1,15}(?:\.[0-9]{1,2})?", raw) and Decimal(raw) > 0, "Invalid price")
    return f"{Decimal(raw):.2f}"


def option_rows(page, current, regular, skipped):
    table = json.loads(html.unescape(one(r'data-product_variations="([^"]+)"', page)))
    require(isinstance(table, list) and table, "Missing option data")
    labels = {}
    for key, block in re.findall(r'<select [^>]*name="(attribute_[^"]+)"[^>]*>(.*?)</select>', page, re.S):
        require(key not in labels, "Repeated option selector")
        choices = labels[key] = {}
        for value, label in re.findall(r'<option value="([^"]+)"[^>]*>(.*?)</option>', block):
            choices[value] = plain(label) if value not in choices else None
    require(labels, "Missing option labels")

    # Count combinations first so conflicting duplicates never select an arbitrary price.
    def combination(item):
        attrs = item.get("attributes") if isinstance(item, dict) else None
        if isinstance(attrs, dict) and set(attrs) == set(labels) and all(isinstance(v, str) for v in attrs.values()):
            return tuple(sorted(attrs.items()))
        return None

    counts = Counter(map(combination, table))
    rows = []
    for index, item in enumerate(table, 1):
        sku = item.get("sku") if isinstance(item, dict) else None
        key = combination(item)
        identity = sku if isinstance(sku, str) and sku.strip() else str(dict(key)) if key else "(unnamed)"
        try:
            require(key and counts[key] == 1, "Missing or duplicate combination")
            require(item.get("variation_is_visible") is True and item.get("variation_is_active") is True,
                    "Hidden or inactive option")
            options = {k: labels[k].get(v) for k, v in item["attributes"].items()}
            require(all(options.values()), "Missing option label")
            require(isinstance(sku, str) and sku.strip(), "Missing option SKU")
            raw = item.get("availability_html")
            require(isinstance(raw, str), "Missing stock message field")
            message = plain(raw) or None
            available = item.get("is_in_stock")
            require(item.get("backorders_allowed") is False and
                    ((available is True and (raw == "" or re.fullmatch(
                        r"(?:(?:only )?[1-9]\d* (?:left )?)?in stock", message or "", re.I)))
                     or (available is False and message == "Out of stock")), "Cannot verify option stock")
            price = amount(item.get("display_price"))
            original = amount(item.get("display_regular_price"))
            require(Decimal(current[0]) <= Decimal(price) <= Decimal(current[-1]), "Outside displayed range")
            require(not regular or original == regular, "Regular price mismatch")
            rows.append(dict(sku=sku, options=options, price=price, regular_price=original,
                             stock_message=message, is_in_stock=available))
        except ValueError as exc:
            skipped.append(f"option {index} {identity} ({exc})")
    require(rows, "No verifiable options")
    values = [r["price"] for r in rows]
    if not skipped:
        require(current[0] == min(values, key=Decimal) and current[-1] == max(values, key=Decimal),
                "Option prices differ from displayed range")
    return rows


def bundle_items(page, starting, offer_price, skipped):
    # A mix-and-match bundle can have a zero base. Verify the advertised
    # minimum against individually displayed prices before using it.
    zero_base = str(offer_price) in ("0", "0.0", "0.00")
    if not zero_base:
        require(amount(offer_price) == starting, "Bundle price mismatch")
    if "data-bundle_form_data=" not in page:
        require(not zero_base, "Unverified bundle minimum")
        return []
    try:
        data = json.loads(html.unescape(one(r'data-bundle_form_data="([^"]+)"', page)))
        require(isinstance(data, dict) and isinstance(data.get("prices"), dict), "Unknown bundle layout")
    except (ValueError, RecursionError):
        require(not zero_base, "Unverified bundle minimum")
        skipped.append("component list (unreadable pricing)")
        return []
    if zero_base:
        require(str(data.get("base_price")) in ("0", "0.0", "0.00"), "Unexpected base price")
    items = []
    for key, value in data["prices"].items():
        name = ""
        try:
            require(key.isdigit(), "Invalid component ID")
            attrs = one(rf'<div\b([^>]*data-bundled_item_id="{key}"[^>]*)>', page)
            name = html.unescape(one(r'data-product_title="([^"]+)"', attrs)).strip()
            require(name and 'data-visible="yes"' in attrs and 'data-type="simple"' in attrs
                    and data["is_priced_individually"][key] == "yes", "Unknown component pricing")
            details = one(rf'data-bundled_item_id="{key}"[^>]*>\s*<div class="bundled_item_wrap">\s*'
                          r'<div\s+class="bundled_item_cart_content"\s*>\s*'
                          r'<div class="bundled_item_cart_details">(.*?)</div>', page)
            shown = plain(details.partition("<p")[0]).removesuffix(" each")
            price = amount(value)
            require(shown.startswith("$") and amount(shown[1:].strip().replace(",", "")) == price,
                    "Component price mismatch")
            stock = plain(one(r'<p class="stock [^"]+">(.*?)</p>', details))
            require(stock, "Missing component stock message")
            items.append(dict(name=name, price=price, stock_message=stock))
        except (ValueError, KeyError, TypeError) as exc:
            skipped.append(f"component {key} {name} ({exc})")
    if zero_base:
        require(items and min((i["price"] for i in items), key=Decimal) == starting,
                "Unverified bundle minimum")
    return items


def parse(page, url):
    page = visible_html(page, keep_scripts=True, prices=True)
    canonical = one(r'<link rel="canonical" href="([^"]+)"', page)
    require("</html>" in page and not NEXT_PAGE.search(page)
            and canonical.removesuffix("/") == url.removesuffix("/"),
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
    require(name and sku and sku == item["sku"] and isinstance(offer["url"], str)
            and offer["url"].removesuffix("/") == url.removesuffix("/") and offer["priceCurrency"] == "AUD",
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
    unstruck_prices(re.sub(r"<del\b[^>]*>.*?</del>", "", price, flags=re.I | re.S) if sale else price)
    current = shown[-1:] if sale else shown
    skipped = []
    components = []
    require(current, "Missing price")
    if kind != "bundle":
        require(amount(offer["price"]) in current, "Price mismatch")
    if kind == "variable":
        require(len(current) <= 2, "Unverified price range")
        rows = option_rows(page, current, shown[0] if sale else None, skipped)
    else:
        require(kind in ("simple", "bundle") and "data-product_variations" not in page,
                "Unknown product layout")
        require(len(current) == 1, "Unverified price range")
        if kind == "bundle":
            require(plain(price).startswith("From:"), "Unverified bundle price")
            components = bundle_items(page, current[0], offer["price"], skipped)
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
                      total=len(rows), paginated=False, note=NOTE, bundle_items=components,
                      partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)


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
        if "/" not in args.product and not re.fullmatch(r"[a-z0-9][a-z0-9-]*", slug):
            slug = normalise(args.product).replace(" ", "-")
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,180}", slug):
            raise InputError("Supply the product slug or exact product URL")
        url += slug + "/"
        page = fetch_text(url)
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
        if meta["partial"]:
            print("Partial listing. Skipped", meta["skipped_count"], *meta["skipped"])
        if meta["stock_discrepancy"]:
            print("Stock messages differ from parent metadata. Availability unknown.")
        for row in rows:
            print(row["sku"], ", ".join((row["options"] or {}).values()),
                  "From AUD" if meta["product_type"] == "bundle" else "AUD", row["price"],
                  "| regular", row["regular_price"] or "unknown", "|", row["stock_message"] or "stock unknown")
        for item in meta["bundle_items"]:
            print("Component", item["name"], "AUD", item["price"], "|", item["stock_message"])
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
