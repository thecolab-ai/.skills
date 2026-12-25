#!/usr/bin/env python3
"""Read Axial NZ appliance parts by search term or exact catalogue SKU."""
import argparse
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "axial.co.nz"
BASE = "https://" + HOST
API = BASE + "/wp-json/wc/store/v1/products"
SIZE = 5
FIELDS = ("id,name,type,permalink,sku,on_sale,prices,is_in_stock,is_on_backorder,"
          "is_purchasable,stock_availability,has_options,is_password_protected")
NOTE = ("Personal use only. Undated NZD prices include GST unless stated otherwise. "
        "Online catalogue flags only. Fit, physical stock and dispatch unknown.")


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


def product(p):
    for key in ("on_sale", "is_in_stock", "is_on_backorder", "is_purchasable",
                "has_options", "is_password_protected"):
        if type(p[key]) is not bool:
            raise ValueError("missing or changed product flag")
    if (p["is_password_protected"] or type(p["id"]) is not int or p["id"] <= 0
            or not isinstance(p["sku"], str) or p["type"] not in ("simple", "variable")
            or not re.fullmatch(re.escape(BASE) + r"/product/[-a-zA-Z0-9_%]+/", p["permalink"])):
        raise ValueError("unrecognised or non-public product")
    name = html.unescape(p["name"]).strip()
    prices = p["prices"]
    if (not name or prices["currency_code"] != "NZD" or prices["currency_minor_unit"] != 2
            or prices["price_range"] is not None):
        raise ValueError("unverified name, currency or single price")
    current = amount(prices["price"])
    regular = amount(prices["regular_price"])
    if p["on_sale"]:
        if current != amount(prices["sale_price"]) or int(prices["price"]) >= int(prices["regular_price"]):
            raise ValueError("conflicting sale price")
    elif current != regular:
        raise ValueError("unexpected price difference")
    stock = p["stock_availability"]
    label = html.unescape(stock["text"]).strip()
    if p["is_on_backorder"]:
        expected = "available-on-backorder"
    else:
        expected = "in-stock" if p["is_in_stock"] else "out-of-stock"
    if stock["class"] != expected or "\ufffd" in name + label:
        raise ValueError("unverified stock or damaged label")
    return dict(id=p["id"], name=name, sku=p["sku"] or None, price_nzd=current,
                regular_nzd=regular, on_sale=p["on_sale"], availability=expected,
                stock_text=label or None, options=p["has_options"] or p["type"] == "variable",
                purchasable=p["is_purchasable"], url=p["permalink"])


def fetch(url):
    return empty_page.no_error(nzfetch.fetch_json(url, allowed_hosts=[HOST], timeout=20, max_bytes=500_000,
                                                  same_page=True))


def confirm_none(url, offset):
    """A bare empty list proves nothing, so ask WordPress to state its own total for the same request."""
    reply = fetch(url + "&_envelope=1")
    total = reply["headers"]["X-WP-Total"]
    if reply["status"] != 200 or reply["body"] != [] or type(total) is not int or not 0 <= total <= offset:
        raise ValueError("empty list not confirmed by the store's own total")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("mode", choices=("search", "sku"))
    parser.add_argument("query", help="part name or exact SKU")
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    url = BASE + "/shop/"

    def meta():
        return provenance(url, "Axial Appliance Servicing Ltd", licence="Personal viewing only")

    try:
        args = parser.parse_args(argv)
        term = args.query.strip()
        if not 1 <= args.page <= 1000 or not 1 <= len(term) <= 100 or not any(c.isalnum() for c in term):
            raise InputError("Supply a product term up to 100 characters and page 1–1000")
        if args.mode == "sku" and ("," in term or args.page != 1):
            raise InputError("Supply one SKU without paging")
        offset = (args.page-1) * SIZE
        params = {args.mode: term, "per_page": SIZE+1, "offset": offset, "_fields": FIELDS}
        url = API + "?" + urlencode(params, safe=",")
        raw = fetch(url)
        if not isinstance(raw, list) or len(raw) > SIZE+1:
            raise ValueError("unexpected response size or type")
        if not raw:
            confirm_none(url, offset)
        if not raw and args.page > 1:
            raise InputError("No matching listings on this page. Check term and page. Stock unknown.")
        ids = [r["id"] for r in raw]
        if len(set(ids)) != len(ids) or any(type(i) is not int or i <= 0 for i in ids):
            raise ValueError("repeated or invalid product ID")
        rows = [product(p) for p in raw[:SIZE]]
        if raw and args.mode == "sku":
            if len(raw) != 1 or (rows[0]["sku"] or "").casefold() != term.casefold():
                raise ValueError("ambiguous or mismatched SKU. Try a name search")
        more = len(raw) > SIZE
        note = NOTE if rows else NOTE + " No matching listings returned. Stock unknown."
        return result_envelope(rows, dict(meta(), page=args.page, returned=len(rows), note=note,
                                         next_page=args.page+1 if more else None, paging_complete=not more,
                                         total=None if more else offset+len(rows), partial=more or args.page > 1))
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
        print("Axial Appliance Servicing Ltd • page", info["page"], "•", info["returned"], "of", info["total"] if info["total"] is not None else "unknown",
              "• next", info["next_page"] or "none")
        print(info["note"])
        for r in data["results"]:
            print(r["name"], "• SKU", r["sku"] or "unknown", "•", r["availability"], r["stock_text"] or "")
            print("  NZD", r["price_nzd"],
                  "sale, regular " + r["regular_nzd"] if r["on_sale"] else "",
                  "• options" if r["options"] else "", "• not purchasable" if not r["purchasable"] else "")
            print(" ", r["url"])
        print(info["source_url"], "retrieved", info["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
