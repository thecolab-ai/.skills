#!/usr/bin/env python3
"""Find Sew It NZ products and check online offers for a particular colour or model."""
import unicodedata
import argparse
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402
import nztime
from provenance import provenance, result_envelope, error_envelope

HOST = "www.sewit.co.nz"
BASE = "https://" + HOST
HANDLE = r"[a-z0-9][a-z0-9-]{0,230}"
NOTE = "Online listing only. No stock quantities, store availability or update time supplied."


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def label(value, *, decoded=False):
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError
    return " ".join((value if decoded else html.unescape(value)).split())


def suggest(page):
    reply = empty_page.no_error(json.loads(page))
    items = reply["resources"]["results"]["products"]
    if (reply != {"resources": {"results": {"products": items}}} or not isinstance(items, list)
            or len(items) > 10):
        raise ValueError("Unexpected suggestion list")
    counts = Counter(x.get("handle") for x in items if isinstance(x, dict) and isinstance(x.get("handle"), str))
    rows, skipped = [], []
    for pos, entry in enumerate(items, 1):
        try:
            handle = entry["handle"]
            if not re.fullmatch(HANDLE, handle) or counts[handle] != 1:
                raise ValueError
            rows.append(dict(title=label(entry["title"]), handle=handle, url=BASE + "/products/" + handle))
        except (ValueError, KeyError, TypeError):
            skipped.append(f"suggestion {pos}")
    if items and not rows:
        raise ValueError("No verifiable suggestions")
    return rows, dict(total=None, paging_complete=False, partial=True, skipped=skipped,
                      note="Up to ten suggestions. Total, further matches and update time unknown.")


class VariantSelector(HTMLParser):
    """Collect actual span attributes, excluding comments and script text."""

    def __init__(self):
        super().__init__()
        self.depth = 0
        self.selectors = 0
        self.spans = []

    def handle_starttag(self, tag, attrs):
        if tag == "div":
            if ("class", "variants visually-hidden") in attrs:
                self.selectors += 1
                self.depth = 1
            elif self.depth:
                self.depth += 1
        elif tag == "span" and self.depth:
            self.spans.append([(k[5:], v) for k, v in attrs if k.startswith("data-")])

    def handle_endtag(self, tag):
        if tag == "div" and self.depth:
            self.depth -= 1


def variant(link, offer, attrs, today):
    stock = {"true": True, "false": False}[attrs["available"]]
    state = "InStock" if stock else "OutOfStock"
    if (offer["@type"] != "Offer" or offer["priceCurrency"] != "NZD"
            or not re.fullmatch("https?://schema.org/" + state, offer["availability"])):
        raise ValueError
    price = offer["price"]
    if (type(price) not in (int, Decimal) or not 0 < price < 10**8
            or price != round(price, 2) or attrs["price"] not in (f"${price:,.2f}", f"${price:.2f}")):
        raise ValueError
    until = date.fromisoformat(offer["priceValidUntil"])
    if until < today or "validFrom" in offer:
        raise ValueError
    sku = label(attrs["sku"], decoded=True) if attrs.get("sku") else None
    if offer.get("sku") and sku and label(offer["sku"]) != sku:
        raise ValueError
    return dict(option=label(attrs["label"], decoded=True), sku=sku, available_online=stock, price_nzd=f"{price:.2f}",
                price_valid_until=until.isoformat(), url=link)


def product(page, url):
    if "</html>" not in page:
        raise ValueError("Truncated product")
    empty_page.whole_list(page)
    scripts = re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)
    group, = (empty_page.no_error(json.loads(s, parse_float=Decimal)) for s in scripts if '"offers"' in s)
    if group["@type"] != "Product" or group["url"] != url or not isinstance(group["offers"], list):
        raise ValueError("Unexpected product or offers")
    if "Enquire Now" in page and all("price" not in o for o in group["offers"]):
        raise ValueError("Enquiry only. No public offer price")
    selector = VariantSelector()
    selector.feed(page)
    selector.close()
    if selector.selectors != 1 or selector.depth:
        raise ValueError("Missing or ambiguous variant selector")
    # Match the two lists by variant ID, including any unmatched or repeated rows.
    options, offers = defaultdict(list), defaultdict(list)
    for i, pairs in enumerate(selector.spans, 1):
        attrs = dict(pairs)
        key = attrs.get("id") or ""
        link = url + "?variant=" + key if re.fullmatch("[1-9][0-9]*", key) else f"option {i}"
        options[link].append(attrs if len(attrs) == len(pairs) else {})
    for i, offer in enumerate(group["offers"], 1):
        link = offer.get("url") if isinstance(offer, dict) else None
        if not isinstance(link, str) or not re.fullmatch(re.escape(url) + r"\?variant=[1-9][0-9]*", link):
            link = f"offer {i}"
        offers[link].append(offer)
    rows, skipped = [], []
    today = nztime.now().date()
    for link in dict.fromkeys([*options, *offers]):
        try:
            attrs, = options[link]
            offer, = offers[link]
            rows.append(variant(link, offer, attrs, today))
        except (ValueError, KeyError, TypeError, ArithmeticError):
            for index in range(max(len(options[link]), len(offers[link]))):
                skipped.append(link.split("?")[-1] + (f" duplicate {index}" if index else ""))
    if not rows:
        raise ValueError("No matching current prices and stock labels")
    return rows, dict(product=label(group["name"]), total=len(rows) + len(skipped), verified=len(rows),
                      skipped=skipped, partial=bool(skipped), paging_complete=True, note=NOTE)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="action", required=True)
    search = sub.add_parser("suggest", allow_abbrev=False)
    search.add_argument("query")
    detail = sub.add_parser("product", allow_abbrev=False)
    detail.add_argument("handle")
    detail.add_argument("--find", help="Part of the option name or SKU")
    for command in (search, detail):
        command.add_argument("--json", action="store_true")
    url = BASE + "/"

    def meta():
        return provenance(url, "Sew It", licence="© Sew It. No open licence identified.")

    try:
        args = parser.parse_args(argv)
        if args.action == "suggest":
            term = " ".join(args.query.split())
            if not 1 <= len(term) <= 100:
                raise Invalid("Enter 1–100 characters")
            url += "search/suggest.json?" + urlencode({"q": term, "resources[type]": "product", "resources[limit]": 10})
        else:
            if not re.fullmatch(HANDLE, args.handle):
                raise Invalid("Supply the product handle from suggest")
            if args.find is not None and not plain(args.find):
                raise Invalid("Enter a nonblank option or SKU")
            url += "products/" + args.handle
        page = nzfetch.fetch_text(url, allowed_hosts=[HOST], timeout=15, max_bytes=3000000, same_page=True)
        if args.action == "suggest":
            rows, info = suggest(page)
        else:
            rows, info = product(page, url)
            if args.find:
                term = plain(args.find)
                rows = [r for r in rows if term in plain(r["option"]) or args.find.strip().casefold() in (r["sku"] or "").casefold()]
                if not rows:
                    if info["partial"]:
                        raise ValueError("No verified match in incomplete options")
                    raise Invalid("No matching option or SKU")
        if not rows:
            info["note"] += " No suggestions listed for these keywords."
        return result_envelope(rows, dict(meta(), **info, returned=len(rows), updated_at=None,
                                          skipped_count=len(info["skipped"])))
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        if args.action == "product" and exc.status == 404 and not exc.limited:
            return error_envelope(2, "Product not found", meta())
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), meta(), retry_after=exc.retry_after)
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        return error_envelope(6, f"Could not verify Sew It listing ({exc})", meta())


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        if "product" in m:
            print(m["product"], m["returned"], "of", m["total"], "options. Price dates in NZ time.")
        else:
            print(m["returned"], "suggestions.")
        print("Partial." if m["partial"] else "", m["note"])
        if m["skipped"]:
            print("Skipped", m["skipped_count"], *m["skipped"])
        for row in data["results"]:
            if "handle" in row:
                print(row["title"], row["handle"], row["url"], sep=" • ")
            else:
                print(row["option"], row["sku"] or "SKU unknown", "NZD " + row["price_nzd"],
                      "price valid until " + row["price_valid_until"],
                      "available" if row["available_online"] else "unavailable", row["url"], sep=" • ")
        print(m["source_url"], "retrieved", m["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
