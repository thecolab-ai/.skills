#!/usr/bin/env python3
"""Search Chef's Complements NZ kitchenware and specials, one page at a time."""
import argparse
from email.utils import parsedate_to_datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qsl, urlencode, urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "www.chefscomplements.co.nz"
BASE = "https://" + HOST
API = BASE + "/wp-json/wc/store/v1/products"
SIZE = 5
OWNER = "Chef's Complements"
LICENCE = "Personal, non-commercial use only. Credit Chef's Complements and link to each listing."
NOTE = ("NZD including GST per listing. Online stock and specials may vary by option. "
        "Catalogue Last-Modified is not a price or inventory timestamp. Freshness unknown.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def verify(test, message):
    if not test:
        raise ValueError(message)


def visible(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", markup)).split())


def catalogue_term(text):
    # Store search distinguishes chef's from chefs, and non-stick from non stick.
    text = re.sub("[`\u00b4\u02bb\u02bc\u2018-\u201b\u2032\uff07]", "'", html.unescape(text))
    text = re.sub('["\u201c-\u201f]', '', text)
    text = re.sub("[\u2010-\u2015\u2212]", "-", text)
    text = "".join(c for c in unicodedata.normalize("NFD", text)
                   if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(text.split()).strip("' ")


def attributes(item):
    details = []
    raw = item.get("attributes", [])
    verify(isinstance(raw, list), "Invalid attributes")
    for attr in raw:
        name = visible(attr["name"]).rstrip(":")
        verify(isinstance(attr["terms"], list), "Invalid attribute terms")
        values = [visible(term["name"]) for term in attr["terms"]]
        verify(name and all(values) and type(attr["has_variations"]) is bool, "Invalid attribute")
        if values:
            details.append(dict(name=name, values=values, has_variations=attr["has_variations"]))
    return details


def prices(item):
    # Some promotion plugins leave prices.price at the pre-discount amount.
    # Read the displayed price and struck-through comparison in price_html.
    units = item["prices"]
    verify(units["currency_code"] == "NZD" and units["currency_minor_unit"] == 2, "Unexpected currency")
    markup = item["price_html"]
    if not markup:
        return None, None
    markup = re.sub(r'<span class="screen-reader-text">[^<]*</span>', '', markup)
    markup = re.sub(r'<div class="diccounted_rate">.*?</div>', '', markup, flags=re.S)
    old = None
    if "<del" in markup or "<ins" in markup:
        sale = re.fullmatch(r'\s*<del\b[^>]*>(.*?)</del>(.*?)<ins\b[^>]*>(.*?)</ins>\s*', markup, re.S)
        if not sale or visible(sale[2]):
            return None, None
        old, markup = visible(sale[1]), sale[3]
    current = visible(markup)
    amount = r"\$\s*(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)\.[0-9]{2}"
    pattern = amount + r"(?:\s*–\s*" + amount + ")?"
    if not re.fullmatch(pattern, current) or old is not None and not re.fullmatch(pattern, old):
        return None, None
    return current, old


def listing(item, specials):
    key = item["id"]
    name = visible(item["name"])
    link = item["permalink"]
    verify(type(key) is int and key > 0 and name and item["is_password_protected"] is False
           and re.fullmatch(re.escape(BASE) + r"/buy-kitchenware-nz/[\w%-]+/", link),
           "Unrecognised product or link")
    for flag in ("has_options", "on_sale", "is_in_stock", "is_on_backorder"):
        verify(type(item[flag]) is bool, "Invalid " + flag)
    verify(not specials or item["on_sale"], "Sale filter not applied")
    stock = item["stock_availability"]
    state = ("available-on-backorder" if item["is_on_backorder"] else
             "in-stock" if item["is_in_stock"] else "out-of-stock")
    verify(stock["class"] == state, "Conflicting stock labels")
    current, old = prices(item)
    try:
        details = attributes(item)
    except (ValueError, KeyError, TypeError):
        # Optional details are independent of the verified price and stock.
        details = None
    return dict(id=key, title=name, sku=(item.get("sku") or "").strip() or None, url=link,
                has_options=item["has_options"], attributes=details, price_nzd=current, struck_out_nzd=old,
                on_sale=item["on_sale"], stock=state, stock_text=visible(stock["text"]) or None)


def parse(data, page, specials):
    status = data["status"]
    if status == 429:
        raise nzfetch.RateLimited("HTTP 429 in catalogue reply. Stop and try again later.",
                                  retry_after=data.get("headers", {}).get("Retry-After"))
    if status in (401, 403):
        raise nzfetch.Blocked(f"Catalogue access refused ({status})")
    if type(status) is int and 500 <= status < 600:
        raise nzfetch.FetchError(f"Catalogue unavailable ({status})")
    verify(type(status) is int and status == 200, "Unexpected catalogue response")
    headers = {key.lower(): value for key, value in data["headers"].items()}
    verify(len(headers) == len(data["headers"]), "Duplicate catalogue headers")
    items = data["body"]
    total, pages = headers["x-wp-total"], headers["x-wp-totalpages"]
    verify(type(total) is int and total >= 0 and type(pages) is int
           and pages == (total + SIZE - 1) // SIZE, "Inconsistent totals")
    expected = max(0, min(SIZE, total - (page - 1) * SIZE))
    verify(isinstance(items, list) and len(items) == expected, "Incomplete catalogue page")
    if page >= pages and "link" in headers:
        verify(not re.search(r"""\brel\s*=\s*['"]?next\b""", headers["link"], re.I),
               "Unexpected continuation on final catalogue page")
    if page > max(1, pages):
        if not total:
            raise Invalid("No matching listings. Try another keyword or remove --sale.")
        raise Invalid(f"Page out of range. Last page is {pages}.")
    if not total:
        verify(set(data) == {"status", "body", "headers"} and "link" not in headers,
               "Conflicting empty catalogue response")
    modified = headers.get("last-modified")
    if modified is not None:
        stamp = parsedate_to_datetime(modified)
        verify(stamp.tzinfo, "Unknown catalogue time zone")
        modified = stamp.isoformat()
    rows, skipped = [], []
    for position, item in enumerate(items, 1):
        try:
            row = listing(item, specials)
            verify(all(row["id"] != r["id"] and row["url"] != r["url"] for r in rows), "Duplicate")
        except (ValueError, KeyError, TypeError, AttributeError):
            label = f"page {page} item {position}"
            if isinstance(item, dict) and item.get("is_password_protected") is False and isinstance(item.get("name"), str):
                label = visible(item["name"]) or label
            skipped.append(label)
            continue
        rows.append(row)
    verify(rows or not total, "No verifiable listings on page")
    return rows, dict(total=total, page=page, pages=pages, returned=len(rows), paging_complete=page >= pages,
                      partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                      next_page=page + 1 if page < pages else None, catalogue_last_modified=modified,
                      note=NOTE if total else "No matching listings. Stock unknown. " + NOTE)


def fetch_reply(url):
    body, content_type, final = nzfetch.fetch_bytes(
        url, allowed_hosts=[HOST], timeout=15, max_bytes=3_000_000, accept="application/json,*/*", expect_json=True)
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != HOST or actual.port not in (None, 443)
            or actual.path.removesuffix("/") != requested.path.removesuffix("/")
            or sorted(parse_qsl(actual.query, keep_blank_values=True, errors="strict"))
            != sorted(parse_qsl(requested.query, keep_blank_values=True, errors="strict"))):
        raise ValueError("Redirect changed the requested page or search parameters")
    if content_type.partition(";")[0].strip().lower() != "application/json":
        raise ValueError("Expected a JSON response")
    return json.loads(body.decode("utf-8"))


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("query", help="Product or brand keywords")
    parser.add_argument("--sale", action="store_true", help="Store's on-sale filter")
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    url = API

    def meta():
        return provenance(url, OWNER, licence=LICENCE)

    try:
        args = parser.parse_args(argv)
        term = catalogue_term(args.query)
        if not term.isprintable() or not 1 <= len(term) <= 100 or args.page < 1:
            raise Invalid("Supply 1–100 printable search characters and a positive page number.")
        params = dict(search=term, per_page=SIZE, page=args.page)
        if args.sale:
            params["on_sale"] = "true"
        url += "?" + urlencode(dict(params, _envelope=1))
        data = fetch_reply(url)
        rows, info = parse(data, args.page, args.sale)
        return result_envelope(rows, dict(meta(), **info))
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), meta(), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
        return error_envelope(6, f"Could not verify catalogue ({exc})", meta())


def main(argv):
    doc = lookup(argv)
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(doc["error"]["message"], file=sys.stderr)
    else:
        info = doc["meta"]
        if info["total"]:
            print(f"{OWNER} • {info['returned']} of {info['total']} • page {info['page']}/{info['pages']}")
        else:
            print(OWNER)
        print(info["note"])
        if info["partial"]:
            print("Partial page. Skipped", info["skipped_count"], "•", " • ".join(info["skipped"]))
        for row in doc["results"]:
            print(row["title"], row["sku"] or "SKU unknown", row["url"], sep=" • ")
            fields = [row["price_nzd"] or "price unknown", row["stock_text"] or row["stock"]]
            if row["has_options"]:
                fields.append("has options")
            if row["attributes"] is None:
                fields.append("attributes unknown")
            if row["on_sale"]:
                fields.append("on sale")
            if row["struck_out_nzd"]:
                fields.append("struck out " + row["struck_out_nzd"])
            print("  " + " • ".join(fields))
            for attr in row["attributes"] or []:
                print("  " + attr["name"], ", ".join(attr["values"]), sep=" • ")
        print(info["source_url"], "retrieved", info["retrieved_at"],
              "catalogue modified", info["catalogue_last_modified"] or "unknown")
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
