#!/usr/bin/env python3
"""Read one Valore Cellars online catalogue page or exact product code."""
import argparse
from collections import Counter
import unicodedata
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qs, urlencode, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "valorecellars.com.au"
ROOT = "https://" + HOST
URL = ROOT + "/wp-json/wc/store/v1/products"
OWNER = "Valore Cellars"
SIZE = 10
NOTE = ("Online GST-inclusive pack prices. No mixed-six offers. Dates, freshness, store prices "
        "and physical stock unknown. Alcohol sales and supply restricted to adults 18+.")
CODE = r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*"


class Invalid(Exception):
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


def unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return fields


def fetch_json(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, accept="application/json,*/*", expect_json=True, **options)
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != HOST or actual.port not in (None, 443)
            or actual.path.removesuffix("/") != requested.path.removesuffix("/")
            or parse_qs(actual.query, keep_blank_values=True) != parse_qs(requested.query, keep_blank_values=True)):
        raise ValueError("Redirect changed the requested page or parameters")
    return json.loads(body.decode("utf-8"), object_pairs_hook=unique_fields)


def amount(value):
    if not re.fullmatch(r"[1-9][0-9]{0,8}", value):
        raise ValueError("Invalid AUD cents")
    return f"{int(value) // 100}.{int(value) % 100:02d}"


def attribute_text(value):
    if not isinstance(value, str):
        raise ValueError("Invalid attribute text")
    text = " ".join(html.unescape(value).split())
    if not text or not text.isprintable() or "\ufffd" in text:
        raise ValueError("Missing or damaged attribute text")
    return text


def attributes(row):
    fields = row.get("attributes", [])
    if not isinstance(fields, list):
        raise ValueError("Invalid product attributes")
    labels = {}
    for field in fields:
        name = attribute_text(field["name"])
        if name in labels or not isinstance(field["terms"], list):
            raise ValueError("Invalid product attribute")
        labels[name] = [attribute_text(term["name"]) for term in field["terms"]]
    return labels


def product(row, code):
    prices = row["prices"]
    if (row["type"] != "simple" or prices["price_range"] is not None
            or prices["currency_code"] != "AUD" or prices["currency_minor_unit"] != 2):
        raise ValueError("Unexpected product options, price range or currency")
    sale = row["on_sale"]
    if type(sale) is not bool or type(row["is_in_stock"]) is not bool:
        raise ValueError("Missing or inconsistent stock or sale flag")
    current, regular = amount(prices["price"]), amount(prices["regular_price"])
    if (sale and (amount(prices["sale_price"]) != current or int(prices["price"]) >= int(prices["regular_price"]))) or (
            not sale and current != regular):
        raise ValueError("Inconsistent current and regular prices")
    title = " ".join(html.unescape(row["name"]).split())
    if (not title or not title.isprintable() or "\ufffd" in title
            or not re.fullmatch(re.escape(ROOT) + "/product/[a-z0-9-]+/", row["permalink"])):
        raise ValueError("Missing title or changed product URL")
    sku = row["sku"]
    if not re.fullmatch(CODE, sku) or (code is not None and sku != code):
        raise ValueError("Unexpected product code")
    return dict(product_code=sku, name=title, attributes=attributes(row),
                price_aud=current, regular_price_aud=regular, on_sale=sale,
                listed_in_stock=row["is_in_stock"], url=row["permalink"])


def parse(doc, page, code, query, skipped):
    if doc["status"] != 200 or set(doc) != {"status", "headers", "body"}:
        raise ValueError("Store declined the product request")
    headers, body = doc["headers"], doc["body"]
    total, pages = headers["X-WP-Total"], headers["X-WP-TotalPages"]
    if (type(total) is not int or total < 0 or type(pages) is not int
            or pages != (total + SIZE - 1) // SIZE or not isinstance(body, list)):
        raise ValueError("Unverifiable product count")
    if not total:
        link = headers.get("Link")
        # A request beyond an empty catalogue can point back to page zero.
        past_end = page > 1 and re.fullmatch(
            r'<' + re.escape(URL) + r'\?page=0#038;[^>]*>; rel="prev"', link or "")
        if body or (link and not past_end):
            raise ValueError("Contradictory empty product page")
        return [], total, pages
    if page > pages:
        raise Invalid(f"Page outside the {pages} listed pages")
    if len(body) != min(SIZE, total - SIZE * (page - 1)):
        raise ValueError("Incomplete product page")
    # Links can have HTML-encoded separators. Only inspect the leading page parameter.
    for rel, expected in (("prev", page - 1), ("next", page + 1)):
        numbers = re.findall(r'[?&]page=(\d+)[^>]*>; rel="' + rel + '"', headers.get("Link", ""))
        if numbers != ([str(expected)] if 1 <= expected <= pages else []):
            raise ValueError("Unexpected page navigation")
    if code is not None and total != 1:
        raise ValueError("Ambiguous product code")
    ids = Counter(r["id"] for r in body if isinstance(r, dict) and type(r.get("id")) is int)
    codes = Counter(r["sku"] for r in body if isinstance(r, dict) and isinstance(r.get("sku"), str))
    rows = []
    previous = 0
    for position, raw in enumerate(body, 1):
        identification = raw if isinstance(raw, dict) else {}
        try:
            key = identification.get("id")
            if type(key) is not int or key <= 0 or ids[key] != 1:
                raise ValueError("Missing or duplicate product ID")
            row = product(raw, code)
            if codes[row["product_code"]] != 1:
                raise ValueError("Duplicate product code")
            if query and not any(plain(query) in plain(row[k]) for k in ("name", "product_code")):
                raise ValueError("Search term absent from title and product code")
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            label = identification.get("name") or identification.get("sku") or f"Listing {position}"
            skipped.append(dict(row=position, label=html.unescape(str(label))[:160], reason=str(exc)))
            continue
        if key < previous:
            raise ValueError("Unordered listings")
        previous = key
        rows.append(row)
    return rows, total, pages


def request(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="action", required=True)
    search = sub.add_parser("search", allow_abbrev=False)
    search.add_argument("query", help="public product search term")
    search.add_argument("--page", type=int, default=1)
    exact = sub.add_parser("code", allow_abbrev=False)
    exact.add_argument("sku", help="exact product code (PLU) from search")
    exact.set_defaults(page=1)
    for p in (search, exact):
        p.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        if args.page < 1:
            raise Invalid("Pages start at 1")
        params = dict(page=args.page, per_page=SIZE, orderby="id", order="asc")
        code = None
        queries = [None]
        if args.action == "code":
            code = args.sku.strip()
            if len(code) > 40 or not re.fullmatch(CODE, code):
                raise Invalid("Use the exact product code printed by search")
            params["sku"] = code
        else:
            query = args.query.strip()
            if not 1 <= len(query) <= 100 or not plain(query):
                raise Invalid("Use a product query of 1 to 100 characters")
            # WooCommerce distinguishes Daniel's and Daniels. Keep apostrophes on the first attempt.
            literal = re.sub("[‘’ʼ]", "'", html.unescape(query))
            literal = re.sub("[‐-―−]", "-", literal)
            queries = [literal]
            if plain(query) != literal.casefold():
                queries.append(plain(query))
        skipped = []
        for query in queries:
            if query:
                params["search"] = query
            url = URL + "?" + urlencode(dict(params, _envelope=1))
            doc = fetch_json(url, allowed_hosts={HOST}, timeout=14, max_bytes=500000)
            if isinstance(doc, dict) and doc.get("status") in (401, 403, 429):
                return error_envelope(4, "Store blocked or rate limited this request", provenance(url, OWNER))
            rows, total, pages = parse(doc, args.page, code, query, skipped)
            if total:
                break
        if not total and args.page > 1:
            raise Invalid("Page outside the 0 listed pages")
        meta = provenance(url, OWNER, licence="Copyright Valore Cellars")
        meta.update(price_date=None, currency="AUD", page=args.page, pages=pages, total=total,
                    returned=len(rows), partial=pages > 1 or bool(skipped), paging_complete=args.page >= pages,
                    skipped_count=len(skipped), skipped=skipped,
                    next_page=args.page + 1 if args.page < pages else None, warning=NOTE)
        if skipped and not rows:
            return error_envelope(6, "Cannot verify any listings on this page", meta)
        if not total:
            meta["warning"] = "No products listed. Stock unknown. " + NOTE
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Cannot verify listings: {exc}", provenance(url, OWNER))


def main(argv):
    data = request(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(OWNER, meta["source_url"], "retrieved", meta["retrieved_at"])
        print("Page", meta["page"], "of", meta["pages"], "|", meta["returned"], "of", meta["total"], meta["warning"])
        if meta["skipped"]:
            print("Partial. Skipped", meta["skipped_count"], meta["skipped"])
        for row in data["results"]:
            print(row["product_code"], row["name"], "AUD", row["price_aud"], "| regular AUD", row["regular_price_aud"],
                  "| on sale", row["on_sale"], "| listed in stock", row["listed_in_stock"], row["url"])
            if row["attributes"]:
                print(" | ".join(f"{key} {', '.join(values)}" for key, values in row["attributes"].items()))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
