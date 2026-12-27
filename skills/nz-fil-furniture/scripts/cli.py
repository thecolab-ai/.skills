#!/usr/bin/env python3
"""Find office furniture in FIL Furniture's New Zealand catalogue."""
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch
from provenance import provenance, result_envelope, error_envelope

HOST = "filfurniture.co.nz"
API = "https://" + HOST + "/wp-json/wc/store/v1/products"
SIZE = 10
NOTE = ("NZD including GST, excluding delivery and installation. Listing prices may be "
        "starting prices. Stock is not guaranteed. Item update times unknown.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def label(value):
    if not isinstance(value, str) or "\ufffd" in value:
        raise ValueError
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", value)).split()) or None


def attribute(attrs, key):
    values = []
    for attr in attrs:
        if attr["taxonomy"] == "pa_" + key:
            if not isinstance(attr["terms"], list):
                raise ValueError
            values.extend(label(t["name"]) for t in attr["terms"])
    return [v for v in values if v] or None


def product(row):
    name = label(row["name"])
    link = row["permalink"]
    if not name or not re.fullmatch(r"https://filfurniture\.co\.nz/product/[\w%-]+/", link):
        raise ValueError
    prices = row["prices"]
    if (row["type"] != "simple" or prices["price_range"] is not None
            or prices["currency_code"] != "NZD" or prices["currency_minor_unit"] != 2):
        raise ValueError
    cents = prices["price"]
    if not re.fullmatch("[0-9]{1,12}", cents) or int(cents) == 0:
        raise ValueError
    whole, fraction = divmod(int(cents), 100)
    attrs = row.get("attributes") or []
    if not isinstance(attrs, list):
        raise ValueError
    availability = row.get("stock_availability") or {}
    return dict(id=row["id"], name=name, sku=label(row.get("sku") or ""),
                listing_price_nzd_incl_gst=f"{whole}.{fraction:02d}",
                stock_label=label(availability.get("text") or ""),
                condition=attribute(attrs, "condition"), location=attribute(attrs, "location"),
                url=link)


def parse(data, page):
    if not isinstance(data, dict) or data.get("status") != 200 or "error" in data or "errors" in data:
        raise ValueError("Missing successful Store API response")
    headers, items = data.get("headers"), data.get("body")
    if not isinstance(headers, dict) or not isinstance(items, list):
        raise ValueError("Missing products or totals")
    total, pages = headers.get("X-WP-Total"), headers.get("X-WP-TotalPages")
    if (type(total) is not int or type(pages) is not int or total < 0
            or pages != (total + SIZE - 1) // SIZE):
        raise ValueError("Inconsistent catalogue totals")
    if not total and (set(data) != {"status", "headers", "body"} or
                      set(headers) - {"X-WP-Total", "X-WP-TotalPages", "Last-Modified", "Allow"}):
        raise ValueError("Unexpected pagination or state on empty catalogue")
    modified = headers.get("Last-Modified")
    if type(modified) is not int or not 0 < modified < 10**10:
        raise ValueError("Invalid catalogue date")
    date = datetime.fromtimestamp(modified, timezone.utc)
    age = datetime.now(timezone.utc) - date
    if age < -timedelta(minutes=5):
        raise ValueError("Catalogue date in the future")
    expected = min(SIZE, max(0, total - (page - 1) * SIZE))
    if len(items) > expected:
        raise ValueError("More products than expected")
    if not expected and (page != 1 or total):
        raise Invalid(f"No matches on page {page} ({total} items over {pages} pages)")
    ids = Counter(r["id"] for r in items if isinstance(r, dict) and type(r.get("id")) is int)
    rows, skipped = [], []
    for index, item in enumerate(items, 1):
        key = item.get("id") if isinstance(item, dict) else None
        try:
            if type(key) is not int or key <= 0 or ids[key] != 1:
                raise ValueError
            rows.append(product(item))
        except (ValueError, KeyError, TypeError, AttributeError):
            skipped.append(f"row {index}" + (f" ID {key}" if type(key) is int else ""))
    for number in range(1, expected - len(items) + 1):
        skipped.append(f"missing item {number} on page {page}")
    if expected and not rows:
        raise ValueError("No verifiable products on expected page")
    note = NOTE
    if not total:
        note += " No products listed for this search. Stock unknown."
    if age > timedelta(days=30):
        note += " Catalogue over 30 days old. Prices and stock may have changed."
    return rows, dict(total=total, page=page, pages=pages, returned=len(rows),
                      paging_complete=pages <= 1, next_page=page + 1 if page < pages else None,
                      partial=bool(skipped), skipped=skipped, skipped_count=len(skipped),
                      latest_data=date.isoformat(), note=note)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("keyword")
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    url = API

    def meta():
        return provenance(url, "FIL Furniture", licence="Commercial website. No open licence identified.")

    try:
        args = parser.parse_args(argv)
        term = args.keyword.strip()
        if not term or len(term) > 100 or not term.isprintable() or not 1 <= args.page <= 9999:
            raise Invalid("Use 1–100 printable search characters and a page from 1 to 9999")
        url += "?" + urlencode(dict(search=term, per_page=SIZE, page=args.page, _envelope=1))
        data = empty_page.no_error(nzfetch.fetch_json(url, allowed_hosts=[HOST], timeout=15, max_bytes=2000000, same_page=True),
                                   ignore=("status",))
        if isinstance(data, dict) and data.get("status") in (401, 403, 429):
            raise nzfetch.Blocked(f"Store API refused request (HTTP {data['status']})")
        rows, detail = parse(data, args.page)
        return result_envelope(rows, dict(meta(), **detail))
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), meta(), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, str(exc), meta())


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"{m['returned']} of {m['total']} matches • page {m['page']} of {m['pages']}")
        print(m["note"])
        if m["partial"]:
            print("Partial page. Skipped", m["skipped_count"], *m["skipped"])
        for r in data["results"]:
            print(r["name"], "SKU " + (r["sku"] or "unknown"), "$" + r["listing_price_nzd_incl_gst"],
                  r["stock_label"] or "stock unknown", ", ".join(r["condition"] or ["condition unknown"]),
                  ", ".join(r["location"] or ["location unknown"]), r["url"], sep=" • ")
        print(m["source_url"], "catalogue modified", m["latest_data"], "retrieved", m["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
