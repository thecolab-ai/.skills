#!/usr/bin/env python3
"""Find Egmont Seeds products and read printed packet and growing labels."""
import argparse
from collections import Counter
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qs, quote, unquote_to_bytes, urlencode, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import provenance, result_envelope, error_envelope

HOST = "egmontseeds.co.nz"
BASE = "https://" + HOST
SEARCH = BASE + "/search"
PRODUCT = BASE + "/products/"
ASCII_HANDLE_CHAR = frozenset("abcdefghijklmnopqrstuvwxyz0123456789-")
SIZE = 24
NOTE = ("Source labels only. Size options may be unavailable. No update date supplied. "
        "Check unusual ranges against the packet.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def read_source(url):
    data, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], timeout=15, max_bytes=2000000)
    requested, received = urlsplit(url), urlsplit(final)
    if (received.scheme != "https" or received.netloc != HOST
            or unquote_to_bytes(received.path.removesuffix("/")) != unquote_to_bytes(requested.path.removesuffix("/"))
            or parse_qs(received.query, keep_blank_values=True, errors="strict")
            != parse_qs(requested.query, keep_blank_values=True, errors="strict")):
        raise ValueError("Redirect changed the requested page or search")
    return data.decode("utf-8-sig")


def normalize_handle(value):
    if not value or any(c.isspace() for c in value):
        raise Invalid("Use the product handle returned by search")
    if re.search(r"%(?![0-9A-Fa-f]{2})", value):
        raise Invalid("Use the product handle returned by search")
    try:
        decoded = unquote_to_bytes(value).decode("utf-8")
    except UnicodeDecodeError as exc:
        raise Invalid("Use the product handle returned by search") from exc
    if not 1 <= len(decoded) <= 200 or decoded[0] == "-":
        raise Invalid("Use the product handle returned by search")
    for ch in decoded:
        if ord(ch) < 128:
            if ch not in ASCII_HANDLE_CHAR:
                raise Invalid("Use the product handle returned by search")
        elif not ch.isprintable() or ch.isspace() or ch == "\ufffd":
            raise Invalid("Use the product handle returned by search")
    return quote(decoded, safe="abcdefghijklmnopqrstuvwxyz0123456789-")


def text(value):
    value = " ".join(html.unescape(value).split())
    if not value or "\ufffd" in value or "<" in value:
        raise ValueError("Unverified field")
    return value


def keyword(value):
    # Shopify ranks typographic variants differently. Leave SKU case intact.
    value = unicodedata.normalize("NFD", value)
    value = "".join(c for c in value if not unicodedata.combining(c) and c not in "\"'‘’“”ʼ")
    value = re.sub("[‐‑‒–—―−]", "-", value.strip())
    if re.fullmatch(r"[a-zA-Z0-9]+(?:-\d+)+", value):
        return value
    return " ".join(value.replace("-", " ").split())


def reversed_days(fields):
    reversed_ranges = []
    for key, value in fields.items():
        interval = re.fullmatch(r"(\d+) to (\d+) Days", value or "")
        if interval and int(interval[1]) > int(interval[2]):
            reversed_ranges.append(key)
    return reversed_ranges


def optional_text(raw, label, skipped):
    if raw:
        try:
            return text(raw)
        except ValueError:
            skipped.append(label)
    return None


def card_labels(part, position, skipped):
    sku = packet = None
    labels = re.findall(r'fd-product-card__meta">\s*SKU ([\w.-]+)(?: · ([^<>]+))?\s*</p>', part)
    if len(labels) == 1:
        sku, size = labels[0]
        packet = optional_text(size, f"result {position} packet", skipped)
    specs = {}
    for i, block in enumerate(part.split('<div class="fd-product-card__spec">')[1:], 1):
        block = block.split("</div>", 1)[0]
        try:
            label, = re.findall(r'fd-product-card__spec-label">\s*<strong>([^<>]+)</strong>', block)
            value, = re.findall(r'fd-product-card__spec-value">([^<>]+)</p>', block)
            label = text(label)
            if label in specs:
                specs[label] = None
                raise ValueError
            specs[label] = text(value)
        except ValueError:
            skipped.append(f"result {position} growing label {i}")
    return dict(sku=sku, packet_label=packet, growing_labels=specs, reversed_day_ranges=reversed_days(specs))


def search(page, query, number):
    title, = re.findall(r"<title>(.*?)</title>", page, re.S)
    hit = re.fullmatch(r'Search: ([0-9,]+) results? found for "(.*)" – (?:Page (\d+)\s*– )?Egmont Seeds',
                       text(title))
    if not hit or hit[2] != query or int(hit[3] or 1) != number:
        raise ValueError("Search or page mismatch")
    total = int(hit[1].replace(",", ""))
    start = (number - 1) * SIZE + 1
    if not total:
        if re.search(r"<(?:h[12]|p|div)\b[^>]*>\s*[^<>]*(?:maintenance|unavailable|unable to load)", page, re.I):
            raise ValueError("Search unavailable")
        _, panel = page.split('id="ProductGridContainer">')
        panel, _ = panel.split("</main>", 1)
        message = "No results found. Check the spelling or use a different word or phrase."
        if (hit[1] != "0" or text(re.sub(r"<[^>]*>", " ", panel)) != message
                or f'<p class="grid-archive__no-results">{message}</p>' not in panel
                or re.search(r"""rel\s*=\s*['"]?next\b""", page, re.I)
                or re.search(r"""\brole\s*=\s*["']?alert\b[^>]*>\s*(?:search\s+)?"""
                             r"""(?:service unavailable|unable to load|temporarily unavailable)""", page, re.I)
                or re.search(r"fd-product-card|/products/|pagination|<a\b", panel, re.I)):
            raise ValueError("Unconfirmed empty search")
        if number > 1:
            raise Invalid("Page outside search results")
        return [], dict(total=0, page=number, next_page=None, paging_complete=True), []
    if total and start > total:
        raise Invalid(f"No page {number} for {total} results")
    if total > SIZE and re.findall(r'aria-current="page"\s+aria-label="Page (\d+)"', page) != [str(number)]:
        raise ValueError("Unexpected pagination")
    grid, = page.split('id="ProductGridContainer">')[1:]
    grid = grid.split("</main>", 1)[0]
    entries, duplicates, skipped = {}, set(), []
    for part in grid.split('<div class="fd-product-card__info">')[1:]:
        part = part.split('class="fd-product-card__media"', 1)[0]
        block = part.split('fd-product-card__price', 1)[0]
        anchor = re.search(r'<a\s+href="/products/([^?"#/\s]+)\?([^"]+)"\s+'
                           r'class="card__title text-display-md"\s*>(.*?)</a>', block, re.S)
        if not anchor:
            continue
        raw_handle, params, title = anchor.groups()
        try:
            pos, = parse_qs(html.unescape(params), keep_blank_values=True).get("_pos", [])
            if not re.fullmatch(r"[0-9]+", pos):
                continue
            position = int(pos)
            if not start <= position < start + SIZE or position > total:
                continue
            if position in entries:
                duplicates.add(position)
                continue
            handle = normalize_handle(raw_handle)
            entries[position] = dict(position=position, title=text(title), handle=handle, url=PRODUCT + handle,
                                     **card_labels(part, position, skipped))
        except ValueError:
            continue
    counts = Counter(item["handle"] for item in entries.values())
    rows = []
    for pos in range(start, min(start + SIZE, total + 1)):
        row = entries.get(pos)
        if not row or pos in duplicates or counts[row["handle"]] != 1:
            skipped.append(f"result {pos}")
        else:
            rows.append(row)
    if not rows:
        raise ValueError("No verifiable product links on this results page")
    more = number * SIZE < total
    return rows, dict(total=total, page=number, next_page=number+1 if more else None,
                      paging_complete=not more), skipped


def product(page, url):
    canonical, = re.findall(r'<link rel="canonical" href="([^"]+)"', page)
    title, = re.findall(r'<h1\s+class="text-display-md">(.*?)</h1>', page, re.S)
    try:
        same = (canonical.startswith(PRODUCT) and url.startswith(PRODUCT)
                and normalize_handle(canonical[len(PRODUCT):]) == normalize_handle(url[len(PRODUCT):]))
    except Invalid:
        same = False
    if not same:
        raise ValueError("Different product")
    skipped, fields = [], {}
    parts = page.split('<div class="fd-product-meta__row">')[1:]
    for pos, part in enumerate(parts, 1):
        block = part.split("</div>", 1)[0]
        label = f"field {pos}"
        try:
            key, = re.findall(r'<p class="fd-product-meta__label">(.*?)</p>', block, re.S)
            label = text(key)
            if label in fields:
                fields[label] = None
                raise ValueError
            value, = re.findall(r'<p class="text-sm fd-product-meta__value">(.*?)</p>', block, re.S)
            fields[label] = text(value)
        except ValueError:
            skipped.append(label)
    sizes = []
    for tag in re.findall(r'<span class="button--pill is-active">(.*?)</span>|'
                          r'<label\s+class="button--pill"\s+for="Size-[0-9]+"\s*>(.*?)</label>', page, re.S):
        try:
            sizes.append(text(tag[0] or tag[1]))
        except ValueError:
            skipped.append("size option")
    if not sizes and not any(fields.values()):
        raise ValueError("No verified packet or growing labels")
    if not sizes:
        skipped.append("size")
    if not parts:
        skipped.append("growing labels")
    skus = re.findall(r'fd-product-title-meta__sku">\s*SKU ([\w.-]+)\s*</p>', page)
    botanical = re.findall(r'fd-product-title-meta__botanical">([^<>]+)</p>', page)
    row = dict(title=text(title), url=url, size_labels=sizes, growing_labels=fields,
               sku=skus[0] if len(skus) == 1 else None,
               botanical_name=optional_text(botanical[0], "botanical name", skipped) if len(botanical) == 1 else None,
               reversed_day_ranges=reversed_days(fields))
    return [row], dict(total=1, paging_complete=True), skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True)
    find = sub.add_parser("search", allow_abbrev=False)
    find.add_argument("keyword")
    find.add_argument("--literal", action="store_true", help="Keep accents, quotes and punctuation in the search")
    find.add_argument("--page", type=int, default=1)
    detail = sub.add_parser("product", allow_abbrev=False)
    detail.add_argument("handle")
    for cmd in (find, detail):
        cmd.add_argument("--json", action="store_true")
    url = SEARCH

    def meta():
        return provenance(url, "Egmont Seeds", licence="© Egmont Seeds. All rights reserved.")

    try:
        args = parser.parse_args(argv)
        if args.command == "search":
            term = " ".join(args.keyword.split()) if args.literal else keyword(args.keyword)
            if not 1 <= len(term) <= 100 or not 1 <= args.page <= 999:
                raise Invalid("Supply a keyword and a page number from 1 to 999")
            url += "?" + urlencode(dict(q=term, type="product", page=args.page))
        else:
            url = PRODUCT + normalize_handle(args.handle)
        page = read_source(url)
        if "</html>" not in page:
            raise ValueError("Incomplete page")
        page = re.sub(r"<!--.*?-->|<(script|style|template|noscript)\b[^>]*>.*?</\1>", "", page, flags=re.S | re.I)
        if re.search(r"<h[12]\b[^>]*>\s*[^<>]*(?:scheduled maintenance|service unavailable)", page, re.I):
            raise ValueError("Site unavailable")
        if args.command == "search":
            rows, info, skipped = search(page, term, args.page)
        else:
            rows, info, skipped = product(page, url)
        return result_envelope(rows, dict(meta(), **info, returned=len(rows), partial=bool(skipped),
                               skipped_count=len(skipped), skipped=skipped,
                               note=NOTE if rows else "No products listed. Availability unknown."))
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        if exc.status == 404 and not exc.limited:
            return error_envelope(2, "Page not found", meta())
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), meta(), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Could not verify Egmont Seeds listing ({exc})", meta())


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(doc["error"]["message"], file=sys.stderr)
    else:
        print(m["returned"], "of", m["total"], "• Next page", m.get("next_page") or "none", m["note"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        for row in doc["results"]:
            print(row["title"], row.get("handle", ""), row["url"])
            if row["sku"]:
                print("SKU", row["sku"])
            if row.get("packet_label"):
                print("Packet", row["packet_label"])
            if row.get("botanical_name"):
                print("Botanical name", row["botanical_name"])
            if "size_labels" in row:
                print("Sizes", ", ".join(row["size_labels"]) or "unknown")
            for key in row["reversed_day_ranges"]:
                print("Reversed range as printed •", key)
            for key, value in row["growing_labels"].items():
                print(key, "•", value or "unknown")
        print(m["source_url"], "retrieved", m["retrieved_at"])
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
