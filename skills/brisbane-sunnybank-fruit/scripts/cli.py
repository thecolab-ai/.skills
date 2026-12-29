#!/usr/bin/env python3
"""Read one Sunnybank Fruit Market retail search or specials page."""
import argparse
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qs, urlencode, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "sunnybankfruit.com.au"
ROOT = "https://" + HOST
URL = ROOT + "/wp-json/wc/store/v1/products"
OWNER = "Sunnybank Fruit"
SIZE = 10
NOTE = ("Online listing only. Price and promotion dates, freshness and physical stock unknown. "
        "Use pack labels in titles only. Product URLs can contain obsolete units.")


def fetch_json(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, accept="application/json,*/*", expect_json=True, **options)
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != requested.scheme or actual.netloc.lower() != requested.netloc.lower()
            or actual.path.removesuffix("/") != requested.path.removesuffix("/")
            or parse_qs(actual.query, keep_blank_values=True) != parse_qs(requested.query, keep_blank_values=True)):
        raise ValueError("Redirect changed the requested source or query")
    return json.loads(body.decode("utf-8"))


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def search_text(value):
    # The store indexes an ASCII hyphen but displays an en dash in product names.
    value = unicodedata.normalize("NFKD", html.unescape(value))
    value = "".join(c for c in value if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    value = re.sub("[\"'`‘-‟ʻʼ]", "", value)
    return " ".join(re.sub("[‐-―−]", "-", value).split())


def amount(value):
    if not re.fullmatch(r"[1-9][0-9]{0,8}", value):
        raise ValueError("Invalid AUD cents")
    return f"{int(value) // 100}.{int(value) % 100:02d}"


def product(row, specials):
    prices = row["prices"]
    if (row["type"] != "simple" or prices["price_range"] is not None
            or prices["currency_code"] != "AUD" or prices["currency_minor_unit"] != 2):
        raise ValueError("Unexpected product options, price range or currency")
    sale = row["on_sale"]
    if type(sale) is not bool or type(row["is_in_stock"]) is not bool or (specials and not sale):
        raise ValueError("Missing or inconsistent stock or sale flag")
    price_note = None
    if not sale and prices["price"] == "0" and prices["regular_price"] == "0" and prices.get("sale_price") in ("0", ""):
        current, regular = None, None
        price_note = "Store lists 0 cents; price unknown."
    else:
        current, regular = amount(prices["price"]), amount(prices["regular_price"])
        if (sale and (amount(prices["sale_price"]) != current or int(prices["price"]) >= int(prices["regular_price"]))) or (
                not sale and current != regular):
            raise ValueError("Inconsistent current and regular prices")
    title = " ".join(html.unescape(row["name"]).split())
    if (not title or not title.isprintable() or "\ufffd" in title
            or not re.fullmatch(re.escape(ROOT) + "/shop/[a-z0-9-]+/", row["permalink"])):
        raise ValueError("Missing title or changed product URL")
    item = dict(name=title, price_aud=current, regular_price_aud=regular, on_sale=sale,
                listed_in_stock=row["is_in_stock"], url=row["permalink"])
    purchasable = row.get("is_purchasable")
    if purchasable is not None and type(purchasable) is not bool:
        raise ValueError("Invalid purchasing flag")
    description = re.sub(r"<[^>]*>", " ", row.get("short_description") or "")
    item.update(is_purchasable=purchasable, short_description=" ".join(html.unescape(description).split()) or None)
    if price_note:
        item["price_note"] = price_note
    return item


def parse(doc, page, specials, search=None):
    if doc["status"] != 200:
        raise ValueError("Store declined the product request")
    headers, body = doc["headers"], doc["body"]
    if len({key.lower() for key in headers}) != len(headers):
        raise ValueError("Ambiguous store headers")
    total, pages = headers["X-WP-Total"], headers["X-WP-TotalPages"]
    if (type(total) is not int or total < 0 or type(pages) is not int
            or pages != (total + SIZE - 1) // SIZE or not isinstance(body, list)):
        raise ValueError("Unverifiable product count")
    if not total and (body or set(doc) != {"body", "headers", "status"}
                      or any(k.lower() in {"link", "location", "retry-after"} for k in headers)):
        raise ValueError("Conflicting zero product count")
    if page > max(1, pages):
        raise Invalid(f"Page outside the {pages} listed pages")
    if len(body) != min(SIZE, total - SIZE * (page - 1)):
        raise ValueError("Incomplete product page")
    # WordPress encodes the first separator as #038; and subsequent ones as &#038;.
    links = headers.get("Link", "").replace("&#038;", "&").replace("#038;", "&")
    adjacent = re.findall(r'<([^>]+)>; rel="(prev|next)"', html.unescape(links))
    expected = {rel: n for rel, n in (("prev", page - 1), ("next", page + 1)) if 1 <= n <= pages}
    if len(adjacent) != len(expected):
        raise ValueError("Unexpected page navigation")
    for link, rel in adjacent:
        base, _, query = link.partition("?")
        params = parse_qs(query, keep_blank_values=True)
        number = expected.pop(rel, None)
        if (base != URL or number is None or params.get("page") != [str(number)]
                or params.get("per_page") != [str(SIZE)]
                or params.get("order", ["asc"]) != ["asc"]
                or params.get("orderby", ["id"]) != ["id"]
                or params.get("on_sale") != (["true"] if specials else None)
                or params.get("search") != ([search] if search is not None else None)):
            raise ValueError("Changed page navigation or filter")
    rows, skipped, seen = [], [], set()
    for pos, raw in enumerate(body, 1):
        try:
            number = raw["id"]
            if type(number) is not int or number <= 0 or number in seen:
                raise ValueError("Invalid or repeated product ID")
            item = product(raw, specials)
        except (ValueError, KeyError, TypeError, AttributeError):
            title = raw.get("name") if isinstance(raw, dict) else None
            name = html.unescape(title) if isinstance(title, str) else ""
            if not name and isinstance(raw, dict) and type(raw.get("id")) is int:
                name = f"product {raw['id']}"
            skipped.append(f"row {pos}" + (f" ({name})" if name else ""))
            continue
        if seen and number < max(seen):
            raise ValueError("Unordered listings")
        seen.add(number)
        rows.append(item)
    if skipped and not rows:
        raise ValueError(f"No verifiable products. Skipped {len(skipped)}: " + ", ".join(skipped))
    return rows, total, pages, skipped


def request(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="action", required=True)
    search = sub.add_parser("search", allow_abbrev=False)
    search.add_argument("query", help="public product search term")
    for p in (search, sub.add_parser("specials", allow_abbrev=False)):
        p.add_argument("--page", type=int, default=1)
        p.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        if args.page < 1:
            raise Invalid("Pages start at 1")
        params = dict(page=args.page, per_page=SIZE, orderby="id", order="asc")
        specials = args.action == "specials"
        terms = [None]
        if specials:
            params["on_sale"] = "true"
        else:
            term = search_text(args.query)
            if not 1 <= len(term) <= 100 or not term.strip("- "):
                raise Invalid("Use a product query of 1 to 100 characters")
            terms = [term]
            if "-" in term:
                alternative = re.sub(r"\s*-\s*", " - ", term).strip()
            else:
                alternative = term.replace(" ", " - ", 1)
            if alternative != term and len(alternative) <= 100:
                terms.append(alternative)

        def read_page(term, number):
            nonlocal url
            params["page"] = number
            if term is not None:
                params["search"] = term
            url = URL + "?" + urlencode(dict(params, _envelope=1))
            doc = fetch_json(url, allowed_hosts={HOST}, timeout=14, max_bytes=500000)
            if isinstance(doc, dict) and doc.get("status") in (401, 403, 429):
                raise nzfetch.Blocked("Store blocked or rate limited this request")
            if isinstance(doc, dict) and type(doc.get("status")) is int and 500 <= doc["status"] < 600:
                raise nzfetch.FetchError("Store unavailable")
            return parse(doc, number, specials, term)

        # An empty later page may have a prev link even with a zero total.
        # Choose the spelling from a verified first page, then request the same filter.
        if len(terms) == 2:
            rows, total, pages, skipped = read_page(terms[0], 1)
            if not total:
                rows, total, pages, skipped = read_page(terms[1], args.page)
            elif args.page > 1:
                rows, total, pages, skipped = read_page(terms[0], args.page)
        else:
            rows, total, pages, skipped = read_page(terms[0], args.page)
        meta = provenance(url, OWNER, licence="Copyright Sunnybank Fruit")
        meta.update(price_date=None, currency="AUD", page=args.page, pages=pages, total=total,
                    returned=len(rows), partial=pages > 1, paging_complete=args.page >= pages,
                    next_page=args.page + 1 if args.page < pages else None, warning=NOTE)
        if skipped:
            meta.update(skipped=skipped, skipped_count=len(skipped), partial=True)
            meta["warning"] += f" Skipped {len(skipped)}: " + ", ".join(skipped)
        if not total:
            meta["warning"] += " None listed. Stock unknown."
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
        if meta["pages"]:
            print("Page", meta["page"], "of", meta["pages"], "|", meta["returned"], "of", meta["total"], meta["warning"])
        else:
            print(meta["warning"])
        for row in data["results"]:
            price = f"AUD {row['price_aud']}" if row["price_aud"] is not None else "price unknown"
            regular = f"AUD {row['regular_price_aud']}" if row["regular_price_aud"] is not None else "unknown"
            print(row["name"], price, "| regular", regular,
                  "| on sale", row["on_sale"], "| listed in stock", row["listed_in_stock"],
                  "| store purchasable", row["is_purchasable"] if row["is_purchasable"] is not None else "unknown",
                  row["url"])
            if row["short_description"]:
                print(row["short_description"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
