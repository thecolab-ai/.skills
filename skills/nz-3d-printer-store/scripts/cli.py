#!/usr/bin/env python3
"""Read one search page from New Zealand's 3D Printer Store."""
import argparse
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qsl, urlencode, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "3dprintingservices.co.nz"
BASE = "https://" + HOST
API = BASE + "/wp-json/wc/store/v1/products"
SIZE = 10
FIELDS = ("id,name,type,permalink,sku,on_sale,prices,is_in_stock,is_on_backorder,"
          "is_purchasable,stock_availability,has_options,is_password_protected,price_html,attributes")
NOTE = ("Undated online listings in NZD excluding GST. Product-level only. "
        "Option stock, local stock, service terms and delivery are unconfirmed.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    text = re.sub("[\u2010-\u2015\u2212]", "-", text)
    # Keep numeric SKU parts together even alongside other search words.
    return " ".join(re.sub(r"(?<!\d)-|-(?!\d)", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def amount(number):
    if not isinstance(number, str) or not re.fullmatch(r"[1-9][0-9]{0,11}", number):
        raise ValueError("unverified price")
    dollars, cents = divmod(int(number), 100)
    return f"{dollars}.{cents:02d}"


def option_labels(attributes):
    if not isinstance(attributes, list):
        raise ValueError("unreadable product attributes")
    labels = []
    for attr in attributes:
        if type(attr["has_variations"]) is not bool:
            raise ValueError("unknown variation flag")
        if not attr["has_variations"]:
            continue
        name = html.unescape(attr["name"]).strip()
        values = [html.unescape(term["name"]).strip() for term in attr["terms"]]
        if not name or not values or not all(values) or "\ufffd" in name + "".join(values):
            raise ValueError("unreadable product options")
        labels.append(dict(name=name, values=values))
    return labels


def product(p):
    for key in ("on_sale", "is_in_stock", "is_on_backorder", "is_purchasable",
                "has_options", "is_password_protected"):
        if type(p[key]) is not bool:
            raise ValueError("missing or changed product flag")
    if (not isinstance(p["name"], str) or p["is_password_protected"] or type(p["id"]) is not int or p["id"] <= 0
            or not isinstance(p["sku"], str) or p["type"] not in ("simple", "variable")
            or not re.fullmatch(re.escape(BASE) + r"/product/[-a-zA-Z0-9_%]+/", p["permalink"])):
        raise ValueError("unrecognised or non-public product")
    name = html.unescape(p["name"]).strip()
    prices = p["prices"]
    if (not name or prices["currency_code"] != "NZD" or prices["currency_minor_unit"] != 2
            or not re.search(
                r'<small class="woocommerce-price-suffix">\+gst</small>\s*$', p["price_html"], re.I)):
        raise ValueError("missing name or unverified currency or tax basis")
    current = amount(prices["price"])
    regular = amount(prices["regular_price"])
    low = high = None
    bounds = prices["price_range"]
    if bounds is not None:
        low, high = amount(bounds["min_amount"]), amount(bounds["max_amount"])
        if (p["type"] != "variable" or low != current
                or int(bounds["min_amount"]) > int(bounds["max_amount"])):
            raise ValueError("unverified price range")
        current = regular = None
    elif p["on_sale"]:
        if current != amount(prices["sale_price"]) or int(prices["price"]) >= int(prices["regular_price"]):
            raise ValueError("conflicting sale price")
    elif current != regular:
        raise ValueError("unexpected price difference")
    visible = re.sub(r"<(del|s|strike)\b[^>]*>.*?</\1>", "", p["price_html"], flags=re.I | re.S)
    visible = re.sub(r'<span class="screen-reader-text">.*?</span>', "", visible, flags=re.I | re.S)
    label = html.unescape(re.sub(r"<[^>]*>", " ", visible)).replace(",", "")
    amounts = re.findall(r"(?<![\d.])\d+\.\d{2}(?!\d)", label)
    if amounts != [current or low] and not (low and amounts == [low, high]):
        raise ValueError("displayed price disagrees with product data")
    stock = p["stock_availability"]
    label = html.unescape(stock["text"]).strip()
    if p["is_on_backorder"]:
        expected = "available-on-backorder"
    else:
        expected = "in-stock" if p["is_in_stock"] else "out-of-stock"
    if stock["class"] != expected or "\ufffd" in name + label + p["sku"]:
        raise ValueError("unverified stock or damaged label")
    return dict(id=p["id"], name=name, sku=p["sku"] or None, price_nzd_ex_gst=current,
                price_min_nzd_ex_gst=low, price_max_nzd_ex_gst=high,
                regular_nzd_ex_gst=regular, on_sale=p["on_sale"], availability=expected,
                stock_text=label or None, options=p["has_options"] or p["type"] == "variable",
                option_labels=option_labels(p.get("attributes", [])) if p["type"] == "variable" else [],
                purchasable=p["is_purchasable"], url=p["permalink"])


def fetch_reply(url):
    body, content_type, final = nzfetch.fetch_bytes(
        url, allowed_hosts=[HOST], timeout=20, max_bytes=500_000, accept="application/json,*/*", expect_json=True)
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != HOST or actual.port not in (None, 443)
            or actual.path.removesuffix("/") != requested.path.removesuffix("/")
            or sorted(parse_qsl(actual.query, keep_blank_values=True, errors="strict"))
            != sorted(parse_qsl(requested.query, keep_blank_values=True, errors="strict"))):
        raise ValueError("Redirect changed the requested page or search parameters")
    if content_type.partition(";")[0].strip().lower() != "application/json":
        raise ValueError("Expected a JSON response")
    return json.loads(body.decode("utf-8"))


def search_terms(term):
    # Keep literal plus signs and numeric SKU separators in the Store API query.
    words = plain(term).split()
    searchable = [part for word in words for part in word.split("-") if any(c.isalnum() for c in part)]
    if not searchable:
        raise InputError("Supply a searchable product term")
    if len(words) > 1 and all(word.isdecimal() for word in words):
        return "-".join(words), []
    if len(words) == 1:
        return term if term.lower() == words[0] else words[0], []
    return max(searchable, key=len), words


def matching_products(raw, term, words, source_offset):
    """Retain unreadable listings as page positions so skips stay visible."""
    selected = []
    previous = 0
    anchor = plain(term)
    for position, item in enumerate(raw, source_offset + 1):
        identifier = item.get("id") if isinstance(item, dict) else None
        if type(identifier) is not int or identifier <= 0:
            selected.append((f"position {position} (unknown ID)", None))
            continue
        if identifier <= previous:
            raise ValueError("repeated or unordered products")
        previous = identifier
        try:
            row = product(item)
            text = plain(row["name"] + " " + (row["sku"] or ""))
            if anchor not in text:
                raise ValueError("unrelated search result")
            if all(word in text for word in words):
                selected.append((identifier, row))
        except (ValueError, KeyError, TypeError, AttributeError):
            selected.append((identifier, None))
    return selected


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("query", help="store search term")
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    url = BASE + "/shop/"

    def meta():
        return provenance(url, "3D Printer Store")

    def request(search, limit, start):
        nonlocal url
        url = API + "?" + urlencode(dict(search=search, orderby="id", order="asc", per_page=limit,
                                         offset=start, _fields=FIELDS), safe=",")
        raw = fetch_reply(url)
        if not isinstance(raw, list) or len(raw) > limit:
            raise ValueError("unexpected response size or type")
        return raw

    try:
        args = parser.parse_args(argv)
        term = args.query.strip()
        if not 1 <= args.page <= 1000 or not 1 <= len(term) <= 100:
            raise InputError("Supply a product term up to 100 characters and page 1–1000")
        offset = (args.page-1) * SIZE
        search, words = search_terms(term)
        # The store searches literal phrases. Filter a complete single-word
        # result before paging so separated words can match a single listing.
        limit = 100 if words else SIZE + 1
        raw = request(search, limit, 0 if words else offset)
        literal_only = bool(words) and len(raw) == limit
        if literal_only:
            # The first batch cannot establish full coverage. Keep the original
            # store phrase search and its own offsets instead of truncating it.
            search, words = term, []
            raw = request(search, SIZE + 1, offset)
        matches = matching_products(raw, search, words, 0 if words else offset)
        if words:
            matches = matches[offset:offset + SIZE + 1]
        if not matches and args.page > 1:
            raise InputError("No matching listings on this page. Check term and page. Stock unknown.")
        rows, skipped = [], []
        for position, (identifier, row) in enumerate(matches, 1):
            if isinstance(identifier, str):
                skipped.append(identifier)
            elif position <= SIZE:
                if row is None:
                    skipped.append(identifier)
                else:
                    rows.append(row)
        if matches and not rows:
            raise ValueError("No verifiable listings on page")
        note = NOTE if matches else "No products listed. Stock unknown. " + NOTE
        if literal_only:
            note = ("Only literal phrase results shown. The broader search reached 100 candidates. "
                    "Other word orders or separated words may match. " + note)
        if skipped:
            note += f" Unverified listings skipped ({len(skipped)}): {skipped}."
        more = len(matches) > SIZE
        return result_envelope(rows, dict(meta(), query=term, page=args.page, returned=len(rows), note=note,
                                         skipped=skipped, skipped_count=len(skipped),
                                         next_page=args.page+1 if more else None, paging_complete=not more,
                                         total=None if more else offset+len(matches),
                                         partial=literal_only or more or args.page > 1 or bool(skipped)))
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), meta(), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Could not verify product page ({exc})", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print("3D Printer Store • page", info["page"], "•", info["returned"], "of", info["total"] if info["total"] is not None else "unknown",
              "• next", info["next_page"] or "none")
        print(info["note"])
        for r in data["results"]:
            print(r["name"], "• SKU", r["sku"] or "unknown", "•", r["availability"], r["stock_text"] or "")
            price = r["price_nzd_ex_gst"] or f"{r['price_min_nzd_ex_gst']}–{r['price_max_nzd_ex_gst']}"
            sale = "sale, regular " + r["regular_nzd_ex_gst"] if r["regular_nzd_ex_gst"] else "sale"
            print("  NZD", price, "ex GST", sale if r["on_sale"] else "",
                  "• options" if r["options"] else "", "• not purchasable" if not r["purchasable"] else "")
            for option in r["option_labels"]:
                print(" ", option["name"], "•", ", ".join(option["values"]))
            print(" ", r["url"])
        print(info["source_url"], "retrieved", info["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
