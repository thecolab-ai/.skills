#!/usr/bin/env python3
"""Read ITM Stratford's public WooCommerce store listings."""
import argparse
import html
import json
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

SITE = "https://www.itmstratford.co.nz"
PRODUCTS = SITE + "/wp-json/wc/store/v1/products"
OWNER = "ITM Stratford"
HOSTS = {"www.itmstratford.co.nz"}
SIZE = 20
NOTE = ("Stratford online listings only. NZD including GST. Freight and any checkout surcharges "
        "are extra. Stock and prices can change. No price or stock update dates published.")


class Invalid(ValueError):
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


def search_terms(query):
    # Keep successful store searches intact, including hyphenated product codes.
    yield query
    normal = re.sub(r"(?<=\d)\s*[x×]\s*(?=\d)", " x ", plain(query))
    if normal != query.casefold() and len(normal) >= 2 and any(c.isalnum() for c in normal):
        yield normal


def arguments(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True)
    search = sub.add_parser("search", help="Search the online catalogue", allow_abbrev=False)
    search.add_argument("query")
    search.add_argument("--page", type=int, default=1)
    sku = sub.add_parser("sku", help="Look up one exact SKU", allow_abbrev=False)
    sku.add_argument("query")
    sku.set_defaults(page=1)
    for command in (search, sku):
        command.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    args.query = args.query.strip()
    if not 2 <= len(args.query) <= 120 or not any(c.isalnum() for c in args.query):
        raise Invalid("Supply 2 to 120 characters including a letter or digit.")
    if args.page < 1:
        raise Invalid("Page must be positive.")
    if args.command == "sku" and "," in args.query:
        raise Invalid("Supply one SKU.")
    return args


def fetch_text(url, *, api=False):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts=HOSTS, timeout=12, max_bytes=2_000_000,
                                         accept="application/json,*/*" if api else "*/*", expect_json=api)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != expected.hostname or actual.port not in (None, 443)
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or parse_qs(actual.query, keep_blank_values=True, errors="strict")
            != parse_qs(expected.query, keep_blank_values=True, errors="strict")):
        raise ValueError("Redirect changed the requested resource or query")
    return body.decode("utf-8")


def unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return fields


def fetch_json(url):
    reply = json.loads(fetch_text(url, api=True), object_pairs_hook=unique_fields)
    if isinstance(reply, dict) and isinstance(reply.get("data"), dict):
        status = reply["data"].get("status")
        if status in (401, 403, 429):
            raise nzfetch.Blocked(f"WordPress denied access ({status})")
        if type(status) is int and 500 <= status < 600:
            raise nzfetch.FetchError(f"WordPress unavailable ({status})")
    return reply


def total_matches(data):
    counts = data["stock_status_counts"]
    if set(data) != {"price_range", "attribute_counts", "rating_counts", "stock_status_counts", "taxonomy_counts"}:
        raise ValueError("Unexpected collection-data response.")
    if not isinstance(counts, list) or len(counts) != 3 or {r["status"] for r in counts} != {
            "instock", "outofstock", "onbackorder"}:
        raise ValueError("Unexpected stock categories.")
    if any(not re.fullmatch(r"[0-9]+", str(r["count"])) for r in counts):
        raise ValueError("Invalid stock totals.")
    total = sum(int(r["count"]) for r in counts)
    if not total and (any(data[k] is not None for k in data if k != "stock_status_counts")
                      or any(set(r) != {"status", "count"} or r["count"] not in ("0", 0) for r in counts)):
        raise ValueError("Unverified zero stock counts.")
    return total


def listing(item):
    key, name, sku, url = item["id"], item["name"], item["sku"], item["permalink"]
    if (type(key) is not int or key <= 0 or not isinstance(name, str) or not name.strip()
            or not isinstance(sku, str) or not re.fullmatch(re.escape(SITE) + r"/product/[\w%-]+/", url)):
        raise ValueError("Invalid product identity.")
    if item["type"] != "simple" or item["is_password_protected"] is not False:
        raise ValueError("Unsupported variable or protected listing.")
    flags = ("is_in_stock", "is_on_backorder", "is_purchasable", "on_sale")
    if any(type(item[k]) is not bool for k in flags):
        raise ValueError("Invalid stock or sale flags.")
    availability = item["stock_availability"]
    label = availability["text"]
    if not isinstance(label, str) or not label.strip():
        raise ValueError("Missing stock label.")
    if not item["is_on_backorder"]:
        expected = "in-stock" if item["is_in_stock"] else "out-of-stock"
        if availability["class"] != expected:
            raise ValueError("Conflicting availability flags.")
    prices = item["prices"]
    if prices["currency_code"] != "NZD" or prices["currency_minor_unit"] != 2 or prices["price_range"] is not None:
        raise ValueError("Unexpected currency, precision or range.")
    cents = prices["price"]
    if not re.fullmatch(r"[0-9]+", cents) or int(cents) <= 0:
        raise ValueError("No verifiable positive price.")
    dollars = f"{int(cents) // 100}.{int(cents) % 100:02d}"
    markup = item["price_html"]
    units = re.findall(r'<span class="uom">([^<>]+)</span>', markup)
    if len(units) != 1 or not units[0].strip() or "(incl. GST)" not in markup:
        raise ValueError("Unverified GST or unit of sale.")
    amounts = re.findall(r"\$\s*([0-9,]+\.[0-9]{2})\s*NZD", html.unescape(re.sub("<[^>]+>", "", markup)))
    if not amounts or amounts[-1].replace(",", "") != dollars:
        raise ValueError("Display price disagrees with store data.")
    labels = item.get("categories")
    categories = [html.unescape(c["name"]).strip() for c in (labels if isinstance(labels, list) else [])
                  if isinstance(c, dict) and isinstance(c.get("name"), str) and c["name"].strip()]
    return dict(categories=categories, product_id=key, name=html.unescape(name).strip(), sku=sku.strip() or None,
                price_nzd=dollars, unit=html.unescape(units[0]).strip(), includes_gst=True,
                stock_text=html.unescape(label), url=url, **{k: item[k] for k in flags})


def modified(page, product):
    urls = re.findall(r'<meta property="og:url" content="([^"]+)"', page)
    dates = re.findall(r'<meta property="article:modified_time" content="([^"]+)"', page)
    if "</html>" not in page or urls != [product["url"]] or len(dates) > 1:
        raise ValueError("Incomplete or unexpected product page.")
    if not dates:
        return None
    stamp = datetime.fromisoformat(dates[0].replace("Z", "+00:00"))
    if stamp.tzinfo is None or stamp > datetime.now(timezone.utc):
        raise ValueError("Invalid page timestamp.")
    return stamp.isoformat()


def run(argv):
    url = PRODUCTS
    try:
        args = arguments(argv)
        count_url = None
        if args.command == "search":
            for term in search_terms(args.query):
                url = PRODUCTS + "/collection-data?" + urlencode({
                    "search": term, "calculate_stock_status_counts": "true"})
                count_url = url
                collection = fetch_json(url)
                total = total_matches(collection)
                if total:
                    break
            offset = SIZE * (args.page - 1)
            if offset and offset >= total:
                raise Invalid(f"Page outside {total} matches.")
            url = PRODUCTS + "?" + urlencode({"search": term, "orderby": "id", "order": "asc",
                                             "per_page": SIZE, "page": args.page})
        else:
            sku = args.query
            url = PRODUCTS + "?" + urlencode({"sku": sku})
            total, offset = 1, 0
        data = fetch_json(url)
        if args.command == "sku" and data == []:
            # A typographic dash may itself be part of a real SKU.
            normal = re.sub("[‐‑‒–—―−]", "-", sku.strip("‘’“”")).strip()
            if normal != sku and len(normal) >= 2:
                sku = normal
                url = PRODUCTS + "?" + urlencode({"sku": sku})
                data = fetch_json(url)
            if data == []:
                total = 0
        if not isinstance(data, list) or len(data) != min(SIZE, total - offset):
            raise ValueError("Product count changed or incomplete page.")
        # Check paging order even when a price or stock field will be skipped.
        ids = [item["id"] for item in data if isinstance(item, dict)
               and type(item.get("id")) is int and item["id"] > 0]
        if ids != sorted(set(ids)):
            raise ValueError("Duplicate or unordered products.")
        rows, skipped = [], []
        for i, item in enumerate(data, offset + 1):
            try:
                rows.append(listing(item))
            except (ValueError, KeyError, TypeError, AttributeError):
                name = item.get("name") if isinstance(item, dict) else None
                label = html.unescape(name).strip() if isinstance(name, str) else ""
                skipped.append(f"Item {i} {label}".strip())
        if skipped and not rows:
            raise ValueError(f"No verifiable products. Skipped {len(skipped)}. " + ", ".join(skipped))
        meta = provenance(url, OWNER)
        if args.command == "sku" and rows:
            if (rows[0]["sku"] or "").casefold() != sku.casefold():
                raise Invalid("No exact SKU match.")
            url = rows[0]["url"]
            page = fetch_text(url)
            rows[0]["product_page_modified"] = modified(page, rows[0])
            meta["latest_data"] = rows[0]["product_page_modified"]
            meta["date_basis"] = ("Product page modification only. Price and stock dates unknown."
                                  if rows[0]["product_page_modified"]
                                  else "Product page modification time not published. Price and stock dates unknown.")
        elif args.command == "search":
            meta.update(count_url=count_url, search_term=term,
                        stock_status_counts={r["status"]: int(r["count"]) for r in collection["stock_status_counts"]})
        last = offset + len(data) == total
        meta.update(total=total, returned=len(rows), page=args.page, paging_complete=last,
                    next_page=None if last else args.page + 1, complete=total == len(rows),
                    note=NOTE, terms_url=SITE + "/terms-conditions/")
        if skipped:
            meta.update(skipped=len(skipped), skipped_names=skipped)
            meta["note"] += f" Skipped {len(skipped)} unverifiable listings. " + ", ".join(skipped)
        if not rows:
            meta["note"] += " No products listed. Stock and catalogue coverage unknown."
        return result_envelope(rows, meta)
    except nzfetch.UnexpectedReply as exc:
        return error_envelope(6, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER),
                              retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
        return error_envelope(2 if isinstance(exc, Invalid) else 6, str(exc), provenance(url, OWNER))


def main(argv):
    out = run(argv)
    error = out.get("error")
    if "--json" in argv:
        print(json.dumps(out, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        meta = out["meta"]
        print(f"{OWNER} | {meta['source_url']} | retrieved {meta['retrieved_at']}")
        print(f"Page {meta['page']} | {meta['returned']} of {meta['total']} matches")
        if "stock_status_counts" in meta:
            counts = meta["stock_status_counts"]
            print(f"Store search {meta['search_term']!r} | all pages | in stock {counts['instock']} "
                  f"| out of stock {counts['outofstock']} | on backorder {counts['onbackorder']}")
        print(meta["note"])
        for row in out["results"]:
            print(f"{row['name']} | SKU {row['sku'] or 'unknown'} | NZD {row['price_nzd']} "
                  f"per {row['unit']} | {row['stock_text']} | backorder {row['is_on_backorder']}")
            if row["categories"]:
                print("Categories", ", ".join(row["categories"]))
            print(row["url"])
            if "product_page_modified" in row:
                print("Product page modified", row["product_page_modified"] or "not published")
        if meta["next_page"]:
            print("Continue with --page", meta["next_page"])
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
