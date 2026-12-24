#!/usr/bin/env python3
"""Read one NZ Number One Shoes & Hannahs search results page."""
import argparse
from datetime import datetime
from decimal import Decimal
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlencode

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "www.numberoneshoesandhannahs.co.nz"
BASE = "https://" + HOST
NOTE = ("NZD search prices per style and colour. No stock, size availability or checkout quote. "
        "Sale end as printed, time zone unspecified. No listing update timestamp.")
BLOCK = "The storefront refused this connection. Try from a New Zealand home connection."


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def offer(variant):
    raw = variant["unitprice"]
    if (variant["currency"] != "NZD" or not re.fullmatch(r"\d+(?:\.\d{1,2})?", str(raw))
            or Decimal(raw) <= 0):
        raise ValueError("Invalid unit price or currency")
    sale = variant.get("sale") or None
    end = variant.get("salefinish") or None
    if sale and not sale.strip():
        raise ValueError("Invalid promotion label")
    if end:
        datetime.strptime(end, "%Y-%m-%d %H:%M:%S")
    return f"{Decimal(raw):.2f}", sale, end


def listing(item):
    colour = item["stylecolour"]
    path = colour["url"]
    variants = colour["variants"]
    title = colour["webtitle"].strip()
    if (not title or item["locale"] != "NZ" or not re.fullmatch(r"/[a-z0-9_-]+", path)
            or not isinstance(variants, list) or not variants):
        raise ValueError("Incomplete style or unexpected product URL")
    # Only give a single listing price if it applies across its variants.
    offers = {offer(v) for v in variants}
    if len(offers) != 1:
        raise ValueError("Price or promotion varies by size. Check the product page.")
    price, sale, end = offers.pop()
    return dict(title=title, url=BASE + path, price_nzd=price, promotion=sale, sale_end=end)


def parse(page, query, number):
    if "Client Challenge" in page:
        raise nzfetch.Blocked(BLOCK)
    if "</html>" not in page or "\ufffd" in page:
        raise ValueError("Truncated or unreadable search page")
    if "couldn't find any products to match your search" in html.unescape(page):
        raise Invalid("No matching products. Try another style or keyword.")
    marker, = re.finditer(r"window\.category\s*=\s*\{\s*\.\.\.", page)
    data, _ = json.JSONDecoder(parse_float=Decimal).raw_decode(page, marker.end())
    if data["type"] != "search":
        raise Invalid("Store redirected to a category. Include a style or another keyword.")
    if data["locale"] != "nz" or data["query"] != query:
        raise ValueError("Storefront or echoed query changed")
    pager = data["pagination"]
    total, size, current = (pager[k] for k in ("totalItems", "itemsPerPage", "currentPage"))
    if not all(type(n) is int and n > 0 for n in (total, size, current)):
        raise ValueError("Invalid page totals")
    if (number - 1) * size >= total:
        raise Invalid("Page is beyond the search results")
    items = data["items"]
    if (number != current or not isinstance(items, list)
            or len(items) != min(size, total - (number - 1) * size)):
        raise ValueError("Unexpected or incomplete page")
    rows = [listing(item) for item in items]
    if len({r["url"] for r in rows}) != len(rows):
        raise ValueError("Repeated listings")
    return rows, total, number * size < total


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("query", help="style or keywords")
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    url = BASE + "/search"

    def meta():
        return provenance(url, "Number One Shoes & Hannahs", licence="No open licence identified.")

    try:
        args = parser.parse_args(argv)
        query = " ".join(args.query.split())
        if not 1 <= len(query) <= 100 or args.page < 1:
            raise Invalid("Use 1–100 characters and a positive page number")
        url += "?" + urlencode(dict(q=query, p=args.page))
        page = nzfetch.fetch_text(url, allowed_hosts=[HOST], timeout=15, max_bytes=2_000_000)
        rows, total, more = parse(page, query, args.page)
        return result_envelope(rows, dict(meta(), page=args.page, returned=len(rows), total=total,
                                          next_page=args.page + 1 if more else None,
                                          paging_complete=len(rows) == total, note=NOTE))
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        blocked = isinstance(exc, nzfetch.Blocked)
        return error_envelope(4 if blocked else 5, BLOCK if blocked else str(exc), meta(),
                              retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Could not verify search results ({exc})", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print("Page", info["page"], "•", info["returned"], "of", info["total"],
              "• next", info["next_page"] or "none")
        print(NOTE)
        for row in data["results"]:
            print(row["title"], "• NZD", row["price_nzd"], row["url"])
            if row["promotion"] or row["sale_end"]:
                print(row["promotion"] or "Offer unknown", "• sale end", row["sale_end"] or "unknown")
        print(info["source_url"], "retrieved", info["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
