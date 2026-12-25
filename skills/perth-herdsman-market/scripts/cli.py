#!/usr/bin/env python3
"""Look up The Herdsman Market's online product and pack prices for personal use."""
import argparse
import html
import json
import re
import sys
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlencode

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch

OWNER = "The Herdsman Market"
HOST = "theherdsman.com.au"
BASE = "https://" + HOST
API = BASE + "/wp-json/wc/store/v1/products"
TERMS = "Personal lookup only. No commercial scraping or resale. " + BASE + "/terms/"
NOTICE = ("Online catalogue only. Price and stock update time unknown. Pickup restrictions, seasonal cutoffs "
          "and substitutions may apply even to in-stock products. Pickup availability unknown.")
AWST = timezone(timedelta(hours=8), "AWST")
SLUG = r"[a-z0-9]+(?:-[a-z0-9]+)*"


class InputError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def amount(value, cents=False):
    if (cents and not isinstance(value, str)) or type(value) not in (int, float, str):
        raise ValueError("Missing or invalid amount")
    if not re.fullmatch(r"[0-9]+" if cents else r"[0-9]+(?:\.[0-9]{1,2})?", str(value)):
        raise ValueError("Unexpected price precision")
    return format(Decimal(str(value)).scaleb(-2 if cents else 0), ".2f")


def text(value):
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value or "<" in value:
        raise ValueError("Missing or changed text field")
    return " ".join(html.unescape(value).split())


def flag(value):
    if type(value) is not bool:
        raise ValueError("Missing product flag")
    return value


def product(item):
    slug = text(item["slug"])
    url = BASE + "/shop/" + slug + "/"
    if (not re.fullmatch(SLUG, slug) or item["permalink"] != url or type(item["id"]) is not int
            or item["type"] not in ("simple", "variable") or flag(item["is_password_protected"])):
        raise ValueError("Unknown or unavailable product")
    prices = item["prices"]
    if prices["currency_code"] != "AUD" or prices["currency_minor_unit"] != 2:
        raise ValueError("Unexpected currency or unit")
    amount_min = amount_max = amount(prices["price"], True)
    span = prices["price_range"]
    if span is not None:
        low = amount(span["min_amount"], True)
        amount_max = amount(span["max_amount"], True)
        if low != amount_min or Decimal(low) > Decimal(amount_max) or item["type"] != "variable":
            raise ValueError("Inconsistent price range")
    variants = item["variations"]
    if not isinstance(variants, list) or bool(variants) != (item["type"] == "variable"):
        raise ValueError("Missing or unexpected variants")
    ids = [v["id"] for v in variants]
    if not all(type(v) is int for v in ids) or len(set(ids)) != len(ids):
        raise ValueError("Invalid variant IDs")
    return dict(product_id=item["id"], name=text(item["name"]), slug=slug, product_url=url,
                price_min_aud=amount_min, price_max_aud=amount_max, variant_count=len(ids),
                online_in_stock=flag(item["is_in_stock"]), on_backorder=flag(item["is_on_backorder"]))


def slug_product(items, slug):
    # The slug endpoint can additionally return a listed variation with the same slug.
    parent, = [v for v in items if v["type"] != "variation"]
    if len(items) == 25 or parent["slug"] != slug:
        raise ValueError("Ambiguous or truncated slug lookup")
    ids = {v["id"] for v in parent["variations"]}
    for child in items:
        if child is parent:
            continue
        if (type(child["id"]) is not int or child["id"] not in ids or child["parent"] != parent["id"]
                or child["slug"] != slug or flag(child["is_password_protected"])):
            raise ValueError("Unverified child variation")
        ids.remove(child["id"])
    return parent


def option_labels(body):
    groups = {}
    for key, choices in re.findall(r'<select [^>]*\bname="(attribute_[^"]+)"[^>]*>(.*?)</select>', body, re.S):
        if key in groups:
            raise ValueError("Duplicate option group")
        groups[key] = {}
        for value, label in re.findall(r'<option value="([^"]+)"[^>]*>([^<]+)</option>', choices):
            code = text(value)
            if code in groups[key]:
                raise ValueError("Duplicate option code")
            groups[key][code] = text(label)
    return groups


def variant_price(variant):
    # Some raw WooCommerce values have fractions of a cent. Use the printed amount.
    raw = variant["display_price"]
    markup = variant["price_html"]
    if not markup:
        return amount(raw)
    match = re.fullmatch(r"\s*\$\s*(\d+\.\d{2})\s*", html.unescape(re.sub("<[^>]+>", "", markup)))
    if not match or not re.fullmatch(r"\d+(?:\.\d+)?", str(raw)):
        raise ValueError("Missing or ambiguous printed variant price")
    if abs(Decimal(str(raw)) - Decimal(match[1])) > Decimal("0.005"):
        raise ValueError("Variant price mismatch")
    return amount(match[1])


def details(item, row):
    body = nzfetch.fetch_text(row["product_url"], allowed_hosts={HOST}, timeout=15, max_bytes=1_500_000, same_page=True)
    if "\ufffd" in body:
        raise ValueError("Invalid product page encoding")
    title, = re.findall(r"<h1\b[^>]*>(.*?)</h1>", body, re.S)
    graph, = re.findall(r'<script type="application/ld\+json" class="rank-math-schema">(.*?)</script>', body, re.S)
    nodes = empty_page.no_error(json.loads(graph))["@graph"]
    page, = [r for r in nodes if r["@type"] == "ItemPage"]
    offer, = [r["offers"] for r in nodes if r["@type"] == "Product"]
    changed = datetime.fromisoformat(page["dateModified"])
    if (changed.tzinfo is None or changed > datetime.now(AWST) + timedelta(minutes=5)
            or text(title) != row["name"] or page["url"] != row["product_url"]
            or offer["priceCurrency"] != "AUD" or offer["url"] != row["product_url"]):
        raise ValueError("Product page, date or currency mismatch")
    if offer["@type"] == "AggregateOffer" and row["variant_count"]:
        if not re.fullmatch(r"[1-9][0-9]*", str(offer["offerCount"])):
            raise ValueError("Invalid offer count")
        row["offer_count"] = int(offer["offerCount"])
        if row["offer_count"] != row["variant_count"]:
            row["variant_warning"] = (
                f"Partial variant list. Page metadata reports {row['offer_count']} offers but only "
                f"{row['variant_count']} variant IDs appear in both sources. Other prices and stock unknown."
            )
        limits = [offer["lowPrice"], offer["highPrice"]]
    elif offer["@type"] == "Offer":
        limits = [offer["price"]] * 2
    else:
        raise ValueError("Unexpected product offer")
    expected = [row["price_min_aud"], row["price_max_aud"]]
    if [amount(v) for v in limits] != expected:
        raise ValueError("Page and catalogue prices disagree")
    stock = offer["availability"].rsplit("/", 1)[-1]
    if (stock not in ("InStock", "OutOfStock", "BackOrder")
            or (stock == "BackOrder" and not row["on_backorder"])
            or (stock != "BackOrder" and (stock == "InStock") != row["online_in_stock"])):
        raise ValueError("Page and catalogue stock labels disagree")
    if "priceValidUntil" in offer and date.fromisoformat(offer["priceValidUntil"]) < datetime.now(AWST).date():
        warning = f"Offer expired on {offer['priceValidUntil']}. Current price unknown."
        row["variant_warning"] = (row.get("variant_warning", "") + " " + warning).strip()
    forms = re.findall(r'data-product_variations="([^"]*)"', body)
    row["variants"] = []
    if row["variant_count"]:
        encoded, = forms
        variants = empty_page.no_error(json.loads(html.unescape(encoded)))
        labels = option_labels(body)
        by_id = {v["id"]: v for v in item["variations"]}
        unspecified = set()
        for v in variants:
            if labels.keys() != v["attributes"].keys():
                raise ValueError("Missing product options")
            options = {}
            for key, value in v["attributes"].items():
                name = key.removeprefix("attribute_")
                if value == "":
                    attrs = by_id[v["variation_id"]]["attributes"]
                    field = name.removeprefix("pa_")
                    attr, = [a for a in attrs if text(a["name"]).casefold().replace(" ", "-") == field]
                    if attr["value"] is not None:
                        raise ValueError("Inconsistent blank product option")
                    options[name] = None
                    unspecified.add(name)
                else:
                    options[name] = labels[key][text(value)]
            if not options or not flag(v["variation_is_visible"]) or type(v["variation_id"]) is not int:
                raise ValueError("Incomplete or hidden option")
            row["variants"].append(dict(variant_id=v["variation_id"], options=options,
                                        price_aud=variant_price(v),
                                        online_in_stock=flag(v["is_in_stock"]),
                                        active=flag(v["variation_is_active"])))
        if unspecified:
            note = "Product options left unspecified by store: " + ", ".join(sorted(unspecified)) + "."
            row["variant_warning"] = (row.get("variant_warning", "") + " " + note).strip()
        ids = sorted(v["variant_id"] for v in row["variants"])
        amounts = [v["price_aud"] for v in row["variants"]]
        if (ids != sorted(v["id"] for v in item["variations"])
                or [min(amounts, key=Decimal), max(amounts, key=Decimal)] != expected):
            raise ValueError("Incomplete or inconsistent product variants")
    elif forms:
        raise ValueError("Unexpected variants on simple product")
    return changed.isoformat()


def fetch(query):
    return empty_page.no_error(nzfetch.fetch_json(query, allowed_hosts={HOST}, timeout=15, max_bytes=2_500_000,
                                                  same_page=True))


def confirm_end(query, count):
    """A bare empty list proves nothing, so ask WordPress to state its own total for the same request."""
    reply = fetch(query + "&_envelope=1")
    total = reply["headers"]["X-WP-Total"]
    if reply["status"] != 200 or reply["body"] != [] or type(total) is not int or total != count:
        raise ValueError("Empty list not confirmed by the store's own total")


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--search", help="online store keyword, at least two characters")
    mode.add_argument("--item", help="product slug from a search, includes variant prices")
    parser.add_argument("--json", action="store_true")
    url = BASE + "/shop/"
    try:
        args = parser.parse_args(argv)
        if args.item is not None:
            if not re.fullmatch(SLUG, args.item):
                raise InputError("Use a product slug from --search")
            url += args.item + "/"
            filters = {"slug": args.item}
        else:
            term = args.search.strip()
            if not 2 <= len(term) <= 80:
                raise InputError("Use 2 to 80 characters for a keyword")
            filters = {"search": term}
            url = API + "?" + urlencode(filters)
        rows = []
        seen = set()
        updated = None
        for page in range(1, 7):
            query = API + "?" + urlencode(dict(filters, page=page, per_page=25, orderby="id", order="asc"))
            items = fetch(query)
            if not isinstance(items, list) or len(items) > 25:
                raise ValueError("Unexpected store response")
            if not items:
                confirm_end(query, len(rows))
                break
            if args.item:
                items = [slug_product(items, args.item)]
            for item in items:
                row = product(item)
                if row["product_id"] in seen or (rows and row["product_id"] <= rows[-1]["product_id"]):
                    raise ValueError("Repeated catalogue page or product")
                seen.add(row["product_id"])
                rows.append(row)
            if args.item:
                updated = details(items[0], row)
                break
            if len(items) < 25:
                break
        else:
            raise ValueError("Too many results to verify. Narrow the keyword.")
        meta = provenance(url, OWNER, licence=TERMS, latest_data=updated)
        issue = (rows[0].get("variant_warning", "") if rows else
                 "No matching online product listed. In-store range unknown.")
        meta.update(partial=bool(rows and issue), total=len(rows), returned=len(rows), paging_complete=True, currency="AUD",
                    product_page_modified=updated, price_updated_at=None, warning=(NOTICE + " " + issue).strip())
        return result_envelope(rows, meta)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, ArithmeticError) as exc:
        code, message = 6, f"Cannot verify online prices: {exc}"
    return error_envelope(code, message, provenance(url, OWNER))


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, data["meta"]["warning"], sep=" | ")
        for row in data["results"]:
            price = row["price_min_aud"]
            if price != row["price_max_aud"]:
                price += "–" + row["price_max_aud"]
            print(row["name"], "AUD", price, "| online in stock", row["online_in_stock"],
                  "| backorder", row["on_backorder"], "|", row["slug"], row["product_url"])
            for v in row.get("variants", []):
                print(" ", v["options"], "AUD", v["price_aud"], "| online in stock", v["online_in_stock"],
                      "| active", v["active"])
        meta = data["meta"]
        print(meta["total"], "products | page modified", meta["product_page_modified"] or "unknown",
              "| retrieved", meta["retrieved_at"], meta["source_url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
