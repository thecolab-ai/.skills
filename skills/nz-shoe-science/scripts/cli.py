#!/usr/bin/env python3
"""Read Shoe Science NZ search results and US shoe size selectors."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import html
from html.parser import HTMLParser
import unicodedata
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qs, urlencode, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import provenance, result_envelope, error_envelope

HOST = "www.shoescience.co.nz"
BASE = "https://" + HOST
HANDLE = r"[a-z0-9][a-z0-9-]{0,199}"
NOTE = ("US shoe sizes. NZD per listed pair. Online selector availability only. "
        "Price and stock dates, quantities and branch stock unknown.")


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


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def specs(block):
    fields = {}
    for key in ("Width", "Terrain", "Stack Offset", "Weight"):
        labels = re.findall(r'ProductItem__ShoeSpecLabel">' + key + r'</span>\s*<span>([^<]+)</span>', block)
        fields[key.lower().replace(" ", "_")] = (clean(labels[0]) or None) if len(labels) == 1 else None
    return fields


def card_price(block, nzd):
    # A "From" amount is only a lower bound. Never use a crossed-out price.
    block = re.sub(r"<(s|del|strike)\b[^>]*>.*?</\1>", "", block, flags=re.I | re.S)
    amounts = re.findall(r'<span class="ProductItem__Price Price Text--subdued"[^>]*>'
                         r'(From <span data-money-convertible>)?\$(\d+)(\.\d{2})?</span>', block)
    if nzd and len(amounts) == 1:
        prefix, dollars, cents = amounts[0]
        return dict(price_nzd=dollars + (cents or ".00"), price_from=bool(prefix))
    return dict(price_nzd=None, price_from=None)


def product_url(handle):
    return BASE + "/products/" + handle


def search(page, query, number):
    nzd = re.findall(r'Shopify\.currency = \{"active":"([^"]+)"', page) == ["NZD"]
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.I | re.S)
    blocks = re.split(r'<div class="Grid__Cell [^"]*">', page)[1:]
    has_next = bool(re.search(r"""\srel\s*=\s*(?:["'][^"'<>]*\s|["']?)next(?=[\s"'/>])""", page, re.I))
    if not blocks and "No results could be found for " in page:
        main, = re.findall(r"<main\b[^>]*>(.*?)</main>", page, re.S)
        if (has_next or "Pagination__NavItem" in page
                or re.search(r"<a\b[^>]*(?:/products/|[?&;]page=)", main, re.I)
                or re.search(r"temporarily unavailable|under maintenance|unable to load", clean(page), re.I)
                or clean(main) != "Search No results could be found for " + query
                or 'data-section-type="search"' not in main or 'class="EmptyState"' not in main
                or 'class="EmptyState__Title ' not in main
                or re.search(r'ProductItem__|SectionHeader__Description|Grid__Cell', main)):
            raise ValueError("Unverified search result")
        if number > 1:
            raise Invalid("No results on this page")
        return [], dict(total=0, page=1, next_page=None, paging_complete=True, skipped=[], latest_data=None,
                        note="No products listed. Stock unknown.")
    header, = re.findall(r'<div class="SectionHeader__Description">(.*?)</div>', page, re.S)
    count, = re.findall(r'^(\d+) results? for "' + re.escape(query) + '"$', clean(header))
    total = int(count)
    if total == 0:
        raise ValueError("Missing search empty state")
    first = (number - 1) * 36 + 1
    if first > total and not blocks:
        raise Invalid("No results on this page")
    active = re.findall(r'<span class="Pagination__NavItem is-active">(\d+)</span>', page)
    if (active != ([str(number)] if total > 36 else []) or has_next != (number * 36 < total)
            or len(blocks) != min(36, total - first + 1)):
        raise ValueError("Unexpected results page")
    rows, skipped, seen = [], [], set()
    misplaced = []
    for block in blocks:
        match = re.search(r'<h3[^>]*>\s*<a href="/products/([^"?]*)\?_pos=(\d+)(?:&[^"]*)?">([^<]+)</a>', block)
        if not match:
            continue
        handle, pos, label = match.groups()
        if len(pos) > 9:
            continue
        pos = int(pos)
        name = clean(label)
        if not first <= pos <= min(first + 35, total) or pos in seen:
            misplaced.append(f"unexpected position {pos} ({name})")
            continue
        seen.add(pos)
        if not name or not re.fullmatch(HANDLE, handle) or any(r["handle"] == handle for r in rows):
            skipped.append(f"position {pos} ({name or 'unknown title'})")
            continue
        rows.append(dict(name=name, handle=handle, url=product_url(handle), **specs(block),
                         **card_price(block, nzd)))
    # A misplaced card usually leaves one gap. Count that record only once.
    gaps = [pos for pos in range(first, min(first + 35, total) + 1) if pos not in seen]
    skipped.extend(misplaced)
    skipped.extend(f"position {pos}" for pos in gaps[len(misplaced):])
    return rows, dict(total=total, page=number, next_page=number + 1 if number * 36 < total else None,
                      paging_complete=total <= 36 and not skipped, skipped=skipped, latest_data=None)


class SizeOptions(HTMLParser):
    """Only the actual option value and disabled attributes control selection."""

    def __init__(self):
        super().__init__()
        self.entries = {}
        self.current = None

    def handle_starttag(self, tag, attrs):
        if tag == "option":
            values = [value for name, value in attrs if name == "value"]
            if len(values) == 1 and re.fullmatch(r"[0-9]{1,20}", values[0] or ""):
                self.current = (int(values[0]), "disabled" not in dict(attrs), [])
            else:
                self.current = None

    def handle_data(self, data):
        if self.current:
            self.current[2].append(data)

    def handle_endtag(self, tag):
        if tag == "option" and self.current:
            key, enabled, parts = self.current
            self.entries.setdefault(key, []).append((" ".join("".join(parts).split()), enabled))
            self.current = None


def sizes(page, handle):
    script, = re.findall(r'<script type="application/json" data-product-json>(.*?)</script>', page, re.S)
    item = json.loads(script)["product"]
    title, = re.findall(r'<h1 class="ProductMeta__Title Heading u-h2">(.*?)</h1>', page, re.S)
    currency, = re.findall(r'Shopify.currency = \{"active":"([^"]+)"', page)
    if (item["handle"] != handle or not clean(title) or clean(title) != item["title"]
            or currency != "NZD" or item["type"] != "Shoes" or "(Shoes in US Sizes)" not in page
            or item["options"] not in (["Size"], ["size"])):
        raise ValueError("Expected this shoe with one US size selector and NZD prices")
    published = item.get("published_at")
    if published is not None:
        stamp = datetime.fromisoformat(published.replace("Z", "+00:00"))
        if not stamp.tzinfo or stamp > datetime.now(timezone.utc):
            raise ValueError("Invalid publication date")
    selector, = re.findall(r'<select id="product-select-\d+"[^>]*>(.*?)</select>', page, re.S)
    options = SizeOptions()
    options.feed(selector)
    options.close()
    variants = item["variants"]
    if not isinstance(variants, list) or not variants:
        raise ValueError("Missing size variants")
    entries = options.entries
    counts = Counter(v["id"] for v in variants if isinstance(v, dict) and type(v.get("id")) is int)
    rows, skipped = [], []
    for pos, v in enumerate(variants, 1):
        try:
            key, size, price, available = v["id"], v["title"], v["price"], v["available"]
            (label, enabled), = entries[key]
            if (type(key) is not int or key <= 0 or counts[key] != 1
                    or type(price) is not int or not 0 < price < 10000000 or type(available) is not bool
                    or not isinstance(size, str) or not size.strip() or size != v["option1"]):
                raise ValueError
            amount = f"{price // 100}.{price % 100:02d}"
            if label != f"{size} - ${amount}" or enabled != available:
                raise ValueError
            rows.append(dict(size_us=size, price_nzd=amount, available_online=available,
                             url=product_url(handle) + f"?variant={key}"))
        except (TypeError, KeyError, ValueError):
            skipped.append(f"variant {pos} ({v.get('title') if isinstance(v, dict) else 'unknown'})")
    for key in sorted(entries.keys() - counts.keys()):
        skipped.append(f"unmatched selector ID {key}")
    return rows, dict(name=clean(title), brand=item.get("vendor"), published_at=published, note=NOTE,
                      total=len(variants), skipped=skipped, paging_complete=True, **specs(page))


def request_key(url):
    parts = urlsplit(url)
    return (parts.scheme, parts.netloc, parts.path,
            parse_qs(parts.query, keep_blank_values=True, errors="strict"))


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True)
    find = sub.add_parser("search")
    find.add_argument("query")
    find.add_argument("--literal", action="store_true", help="keep original spelling and punctuation")
    find.add_argument("--page", type=int, default=1)
    shoe = sub.add_parser("sizes")
    shoe.add_argument("handle")
    for child in (find, shoe):
        child.add_argument("--json", action="store_true")
    url = BASE + "/"

    def meta():
        return provenance(url, "Shoe Science", licence="© Shoe Science. No open licence identified.")

    try:
        args = parser.parse_args(argv)
        if args.command == "search":
            query = " ".join(args.query.split())
            if not args.literal and plain(query) != query.casefold():
                query = plain(query)
            if not any(c.isalnum() for c in query) or len(query) > 100 or not 1 <= args.page <= 10000:
                raise Invalid("Supply product keywords up to 100 characters and a positive page")
            url = BASE + "/search?" + urlencode(dict(q=query, type="product", page=args.page))
        else:
            if not re.fullmatch(HANDLE, args.handle):
                raise Invalid("Use the product handle from search")
            url = product_url(args.handle)
        raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], timeout=15, max_bytes=1500000)
        if request_key(final) != request_key(url):
            raise ValueError("Redirect changed the requested page or query")
        body = raw.decode("utf-8")
        if "</html>" not in body or "\ufffd" in body:
            raise ValueError("Incomplete page")
        if args.command == "search":
            rows, info = search(body, query, args.page)
        else:
            rows, info = sizes(body, args.handle)
        if not rows and info["total"]:
            raise ValueError("No verifiable rows")
        count = len(info["skipped"])
        return result_envelope(rows, dict(meta(), **info, returned=len(rows), partial=bool(count), skipped_count=count))
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), meta(), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Could not verify Shoe Science listing ({exc})", meta())


def measurements(record):
    return [f"{label} {record[key]}" for key, label in (("stack_offset", "stack offset"), ("weight", "weight"))
            if record[key]]


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(m["returned"], "of", m["total"], "•", m["source_url"], "retrieved", m["retrieved_at"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        if not data["results"]:
            print(m["note"])
        if "page" in m:
            print("Page", m["page"], "• next", m["next_page"] or "none", "• update date unknown")
        else:
            print(m["brand"] or "", m["name"], m["width"] or "width unknown", m["terrain"] or "terrain unknown",
                  *measurements(m))
            print("Page published", m["published_at"] or "unknown", "•", m["note"])
        for r in data["results"]:
            if "handle" in r:
                print(r["name"], r["width"] or "width unknown", r["terrain"] or "terrain unknown",
                      *measurements(r),
                      ("from " if r["price_from"] else "") + "NZD " + r["price_nzd"]
                      if r["price_nzd"] else "price unknown", r["handle"], r["url"], sep=" • ")
            else:
                print("US", r["size_us"], "NZD", r["price_nzd"],
                      "available online" if r["available_online"] else "unavailable online", r["url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
