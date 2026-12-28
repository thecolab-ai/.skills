#!/usr/bin/env python3
"""Read Garden Express Australia's public search suggestions and product pages."""
import argparse
from collections import Counter
import html
from html.parser import HTMLParser
import json
import re
import sys
import unicodedata
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "gardenexpress.com.au"
SITE = "https://" + HOST
HANDLE = re.compile(r"[a-z0-9][a-z0-9_-]{0,249}")
SEARCH_NOTE = "Predictive suggestions only. Total matches and further results unknown."
PRODUCT_NOTE = "Store labels only. No delivery eligibility, dispatch date or price/stock update time."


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


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != requested.scheme or actual.netloc.lower().removesuffix(":443") != requested.netloc
            or actual.path.removesuffix("/") != requested.path.removesuffix("/")
            or parse_qs(actual.query, keep_blank_values=True) != parse_qs(requested.query, keep_blank_values=True)):
        raise ValueError("Redirect changed the requested page or search parameters")
    return body.decode("utf-8")


def unique_fields(pairs):
    record = dict(pairs)
    if len(record) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return record


def fetch_json(url, **options):
    text = fetch_text(url, accept="application/json,*/*", expect_json=True, **options)
    return json.loads(text, object_pairs_hook=unique_fields)


def request(argv):
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    search = sub.add_parser("search", help="Predictive product suggestions", allow_abbrev=False)
    search.add_argument("query", help="Plant or bulb keywords")
    search.add_argument("--literal", action="store_true", help="Keep the original spelling and punctuation")
    search.add_argument("--limit", type=int, default=5, choices=range(1, 11))
    product = sub.add_parser("product", help="Check one product page", allow_abbrev=False)
    product.add_argument("handle", help="Handle returned by search")
    product.add_argument("--variant", help="Numeric option ID from a product result URL")
    for command in (search, product):
        command.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "product":
        if not HANDLE.fullmatch(args.handle):
            raise InputError("Use the product handle from search")
        if args.variant is not None and not re.fullmatch(r"[1-9][0-9]{0,19}", args.variant):
            raise InputError("Use the numeric variant ID from the product URL")
        return args, SITE + "/products/" + args.handle
    term = args.query.strip() if args.literal else plain(args.query)
    if not any(c.isalnum() for c in term) or max(len(term), len(args.query)) > 160 or not term.isprintable():
        raise InputError("Enter 1–160 printable characters including a letter or number")
    params = {"q": term, "resources[type]": "product", "resources[limit]": args.limit,
              "resources[options][fields]": "title,variants.sku"}
    return args, SITE + "/search/suggest.json?" + urlencode(params)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def label(item, key):
    value = item[key]
    require(isinstance(value, str) and value.strip(), f"Invalid {key}")
    return value


def suggestion_prices(item):
    low, high = item.get("price_min"), item.get("price_max")
    if (all(isinstance(v, str) and re.fullmatch(r"[0-9]{1,8}\.[0-9]{2}", v) for v in (low, high))
            and 0 < int(low.replace(".", "")) <= int(high.replace(".", ""))):
        return {"price_min": low, "price_max": high}
    return {}


def suggestions(data, limit):
    if any(key in level for level in (data, data["resources"], data["resources"]["results"])
           for key in ("error", "errors")):
        raise ValueError("Suggestion service error")
    products = data["resources"]["results"]["products"]
    require(isinstance(products, list) and len(products) <= limit, "Unexpected suggestion list")
    if not products:
        require(data == {"resources": {"results": {"products": []}}}, "Unverified empty suggestions")
    rows, skipped, seen = [], [], set()
    for index, item in enumerate(products, 1):
        name = f"suggestion {index}"
        try:
            handle = label(item, "handle")
            if not HANDLE.fullmatch(handle):
                raise ValueError("Invalid handle")
            name = handle
            path = "/products/" + handle
            if handle in seen or label(item, "url").split("?")[0] != path:
                raise ValueError("Duplicate or mismatched suggestion")
            row = dict(title=label(item, "title"),
                       handle=handle, url=SITE + path, **suggestion_prices(item))
        except (ValueError, KeyError, TypeError):
            skipped.append(name)
            continue
        rows.append(row)
        seen.add(handle)
    if skipped and not rows:
        raise ValueError("No verifiable suggestions. Skipped " + ", ".join(skipped))
    info = dict(total=None, complete=False, limit=limit, latest_data=None,
                note=SEARCH_NOTE if rows else "No suggestions listed. Availability unknown. " + SEARCH_NOTE)
    if any("price_min" in row for row in rows):
        info["note"] += " Suggestion currency unconfirmed. Check product for AUD prices."
    report_skips(info, skipped)
    return rows, info


def report_skips(info, skipped):
    info.update(skipped_count=len(skipped), skipped=skipped)
    if skipped:
        info["complete"] = False
        info["note"] += f" Skipped {len(skipped)}: " + ", ".join(skipped) + "."


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


class OptionAttributes(HTMLParser):
    def __init__(self):
        super().__init__()
        self.options = []

    def handle_starttag(self, tag, attrs):
        if tag == "option":
            require(len(dict(attrs)) == len(attrs), "Repeated option attribute")
            self.options.append(dict(attrs))


def options(page):
    select = re.findall(r'<select name="id" id="Variants-[^>]+>(.*?)</select>', page, re.S)
    require(len(select) == 1, "Missing or ambiguous product selector")
    parser = OptionAttributes()
    parser.feed(select[0])
    parser.close()
    entries = re.findall(r"<option\b[^>]*>(.*?)</option>", select[0], re.S)
    require(len(entries) == len(parser.options) == select[0].count("<option")
            and sum("selected" in attrs for attrs in parser.options) == 1,
            "Incomplete product selector")
    variants = {}
    for attrs, text in zip(parser.options, entries):
        key = attrs.get("value") or ""
        if not re.fullmatch(r"[1-9][0-9]{0,19}", key):
            require("selected" not in attrs, "Invalid selected ID")
            continue
        require(key not in variants, "Ambiguous variant ID")
        variants[key] = (clean(text), "selected" in attrs, "disabled" in attrs)
    return variants, len(entries)


def stock_labels(page):
    alerts = re.findall(r'<div class="alert stock-state-alert--[^>]+>(.*?)</div>', page, re.S)
    labels = re.findall(r'<script type="application/json" data-ge-image-pill-labels>(.*?)</script>', page, re.S)
    require(len(alerts) == 1 and len(labels) == 1, "Missing stock labels")
    require("<div" not in alerts[0] and alerts[0].count("</span>") == 1, "Changed stock panel")
    pills = json.loads(labels[0], object_pairs_hook=unique_fields)
    require(isinstance(pills, dict) and clean(alerts[0]), "Invalid stock labels")
    return clean(alerts[0]), pills


def detail(data, page, handle, variant=None):
    require("error" not in data and "errors" not in data, "Product service error")
    product = data["product"]
    require(product["handle"] == handle, "Unexpected product")
    url = SITE + "/products/" + handle
    variants, option_count = options(page)
    alert, badges = stock_labels(page)
    blocked = re.findall(r'data-blocked-states="([^"]*)"', page)
    states = None
    if len(blocked) == 1:
        states = blocked[0].split(",") if blocked[0] else []
        require(set(states) <= {"VIC", "SA", "WA", "NT", "QLD", "NSW", "ACT", "TAS"}, "Unknown state")
    if variant:
        url += "?variant=" + variant
        require(variant in variants and variants[variant][1], "Requested option was not selected")
    source = product["variants"]
    require(isinstance(source, list) and source, "Missing variants")
    supplied = re.findall(r'<div [^>]*data-ge-supplied-as>(.*?)</div>', page, re.S)
    form = clean(supplied[0]) if len(supplied) == 1 else None
    title = label(product, "title")
    counts = Counter(str(item["id"]) for item in source if isinstance(item, dict) and "id" in item)
    rows, skipped, seen = [], [], set()
    for index, item in enumerate(source, 1):
        name = f"variant {index}"
        try:
            key = str(item["id"])
            require(re.fullmatch(r"[1-9][0-9]{0,19}", key), "Invalid ID")
            name = key
            if key in seen:
                continue
            seen.add(key)
            require(counts[key] == 1, "Ambiguous variant")
            text, selected, disabled = variants[key]
            option, price = label(item, "title"), label(item, "price")
            require(item["price_currency"] == "AUD" and re.fullmatch(r"[0-9]+\.[0-9]{2}", price)
                    and int(price.replace(".", "")) > 0, "Invalid AUD price")
            expected = option + (" - Sold Out" if disabled else "") + " - $" + price
            require(text.replace(",", "") == expected.replace(",", ""), "Page and product feed disagree")
            badge = clean(badges[key])
            sku = label(item, "sku")
            if selected:
                stock = alert
                unavailable = ("out of stock", "sold out", "out of season")
                require(disabled == any(term in stock.lower() for term in unavailable),
                        "Selected stock label disagrees with selector")
            else:
                stock = None if disabled else badge or None
        except (ValueError, KeyError, TypeError):
            skipped.append(name)
            continue
        if option == "Default Title":
            size = re.search(r"Product Options:\s*<span[^>]*>([^<]+)</span>", page)
            option = clean(size[1]) if size and len(source) == 1 else None
        rows.append(dict(title=title, option=option, sku=sku, supplied_as=form, variant_id=key,
                         price_aud=price, stock_label=stock, selector_label="Sold Out" if disabled else None,
                         blocked_states=states, url=SITE + "/products/" + handle + "?variant=" + key))
    # Count missing feed rows without double-counting an item whose ID was unreadable.
    missing = sorted((set(variants) | set(badges)) - seen)
    for i, name in enumerate(skipped):
        if name.startswith("variant ") and missing:
            skipped[i] = missing.pop()
    skipped.extend(missing)
    for i in range(len(rows) + len(skipped), option_count):
        skipped.append(f"unidentified option {i + 1}")
    require(rows, "No verified product options. Skipped " + ", ".join(skipped))
    total = len(rows) + len(skipped)
    if variant:
        rows = [row for row in rows if row["variant_id"] == variant]
        require(rows, "Cannot verify requested variant " + variant)
    complete = states is not None and all(row["stock_label"] and row["option"] for row in rows)
    info = dict(total=total, complete=complete, latest_data=None, note=PRODUCT_NOTE, product_page=url)
    report_skips(info, skipped)
    return rows, info


def render(doc):
    meta = doc["meta"]
    print(f"Garden Express Australia • {meta['retrieved_at']} • {meta['source_url']}")
    print(f"{meta['returned']} returned • {meta['note']}")
    for row in doc["results"]:
        print(f"{row['title']} • {row['url']}")
        if "sku" in row:
            states = row["blocked_states"]
            restrictions = "unknown" if states is None else ", ".join(states) or "none listed"
            print(f"  {row['sku']} • {row['option'] or 'size unknown'} • AUD {row['price_aud']}")
            if row["supplied_as"]:
                print("  " + row["supplied_as"])
            stock = row["stock_label"] or "stock unknown"
            if row["selector_label"]:
                stock += f" (selector: {row['selector_label']})"
            print(f"  {stock} • shipping exclusions: {restrictions}")
        else:
            print("  " + row["handle"])
            if "price_min" in row:
                print("  Suggestion price", row["price_min"], "to", row["price_max"], "(currency unconfirmed)")


def main(argv):
    url = SITE
    retry = None

    def metadata():
        return provenance(url, "Garden Express Australia")

    try:
        args, url = request(argv)
        options = dict(timeout=10, allowed_hosts={HOST}, max_bytes=6_000_000)
        if args.command == "search":
            rows, info = suggestions(fetch_json(url, **options), args.limit)
        else:
            feed = url + ".json"
            if args.variant:
                url += "?variant=" + args.variant
            page = fetch_text(url, **options)
            url = feed
            rows, info = detail(fetch_json(url, **options), page, args.handle, args.variant)
        doc = result_envelope(rows, dict(metadata(), **info, returned=len(rows), price_stock_as_of=None))
        code = 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        retry = exc.retry_after
        if isinstance(exc, nzfetch.Blocked):
            code, message = 4, f"network error: blocked: {exc}"
        elif exc.status == 404 and args.command == "product" and not exc.limited:
            code, message = 2, "Product handle not found (HTTP 404)"
        elif isinstance(exc, (nzfetch.UnexpectedReply, nzfetch.ResponseTooLarge)):
            code, message = 6, f"Invalid reply: {exc}"
        else:
            code, message = 5, f"network error: {exc}"
    except (ValueError, KeyError, TypeError, RecursionError) as exc:
        code, message = 6, f"Unexpected Garden Express response: {exc}"
    if code:
        doc = error_envelope(code, message, metadata(), retry_after=retry)
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif code:
        print(f"Error: {message} ({url})", file=sys.stderr)
    else:
        render(doc)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
