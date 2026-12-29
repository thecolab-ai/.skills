#!/usr/bin/env python3
"""Search Godfreys Australia for vacuum cleaners, bags, filters and parts."""
import argparse
from collections import Counter
import html
import json
import re
import sys
import unicodedata
from decimal import Decimal
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlencode, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

ROOT = "https://www.godfreys.com.au/"
SEARCH = ROOT + "search"
SIZE = 24
NOTE = ("Undated catalogue matches. Compatibility, stock without an availability label, "
        "sale validity, pickup and delivery costs unknown.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def plain(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def search_term(value):
    """Keep model case and hyphens when normalising copied catalogue text."""
    # Decode complete entities only. A literal ampersand can be part of a model.
    value = re.sub(r"&(?:#\d+|#[xX][\da-fA-F]+|[a-zA-Z]\w*);", lambda m: html.unescape(m[0]), value)
    value = re.sub("[\"'\u02bb\u02bc\u2018-\u201f\uff07]", "", value)
    # Preserve fractions, superscripts and brand spellings such as Kärcher.
    value = unicodedata.normalize("NFD", value).replace("\u0304", "")
    value = unicodedata.normalize("NFC", "".join(c for c in value if unicodedata.category(c) != "Cf"))
    return " ".join(re.sub("[\u2010-\u2015\u2212]", "-", value).split())


def availability_counts(page, total):
    # Desktop and mobile facets repeat the catalogue-wide search counts.
    counts = {}
    for label, key in (("In stock", "in_stock"), ("Out of stock", "out_of_stock")):
        marker = f'class="facet-checkbox__text-label">{label}</span>'
        values = re.findall(re.escape(marker) + r"\s*\(([0-9]+)\)", page)
        if len(values) != page.count(marker) or len(set(values)) != 1:
            return None
        counts[key] = int(values[0])
    return counts if sum(counts.values()) == total else None


def price(value):
    match = re.fullmatch(r"\$([0-9]{1,3}(?:,[0-9]{3})*\.[0-9]{2}) AUD", value)
    require(match, "Missing or unfamiliar AUD price")
    return match[1].replace(",", "")


def card(markup):
    links = re.findall(r'<a\b[^>]*href="/products/((?:[A-Za-z0-9_.~-]|%[0-9A-Fa-f]{2})+)(?:\?[^"]*)?"[^>]*'
                       r'class="full-unstyled-link"[^>]*>(.*?)</a>', markup, re.S)
    products = {(slug, plain(title)) for slug, title in links}
    require(len(links) == 2 and len(products) == 1, "Changed product links")
    slug, title = products.pop()
    decoded = unquote(slug, errors="strict")
    require(re.fullmatch(r"[\w.®™©~-]+", decoded) and decoded not in (".", ".."), "Unexpected product path")
    require(title and "\ufffd" not in markup, "Missing or damaged product title")
    prices = re.findall(r'<(s|span) class="price-item [^"]*">(.*?)</(?:s|span)>', markup, re.S)
    # Only the former price is struck through. The final unit slot nests empty spans.
    require([tag for tag, _ in prices] == ["span", "s", "span", "span"]
            and all("<" not in value for _, value in prices[:3]), "Changed or withdrawn price")
    shown, crossed, sale, unit = [plain(value) for _, value in prices]
    require(shown == sale and not unit, "Ambiguous price or unit")
    sold = "price--sold-out" in markup
    on_sale = "price--on-sale" in markup
    badges = [plain(x) for x in re.findall(r'<span\b[^>]*class="badge [^"]*"[^>]*>(.*?)</span>', markup, re.S)]
    # Some non-sale templates carry a hidden zero comparison price.
    if not on_sale and crossed == "$0.00 AUD":
        crossed = ""
    if crossed:
        require(Decimal(price(crossed)) > Decimal(price(shown)), "Conflicting sale prices")
    if sold:
        require(badges in (["Sold out"] * 2, ["Pre-order"] * 2), "Missing availability badge")
    else:
        require(badges == (["Sale"] * 2 if on_sale else []), "Unexpected product badge")
    require(on_sale == bool(crossed), "Inconsistent sale labels")
    return dict(title=title, price_aud=price(shown), crossed_out_aud=price(crossed) if crossed else None,
                on_sale=on_sale, availability_label=badges[0] if sold else None, url=ROOT + "products/" + slug)


def search_key(url):
    parts = urlsplit(url)
    params = parse_qs(parts.query, keep_blank_values=True, errors="strict")
    # The first page may be implicit. Preserve repeated parameters to detect conflicts.
    params.setdefault("page", ["1"])
    return parts.scheme, parts.hostname, parts.path.rstrip("/"), params


def fetch_search(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"www.godfreys.com.au"}, timeout=12, max_bytes=2_000_000)
    if search_key(final) != search_key(url):
        raise ValueError("Redirect changed the search, filters or page")
    return body.decode("utf-8", "replace")


def parse(page, query, number):
    page = visible_html(page, prices=True)
    page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.I | re.S)
    require("</html>" in page, "Incomplete search page")
    title, = re.findall(r"<title>(.*?)</title>", page, re.S)
    header = re.fullmatch(r'Search: ([0-9]+) results? found for "(.*?)" – (?:Page ([0-9]+) – )?Godfreys .*',
                          plain(title))
    require(header and header[2] == query, "Changed or mismatched search term")
    total = int(header[1])
    next_link = re.search(r"""rel\s*=\s*['"]?next\b""", page, re.I)
    cards = re.findall(r'<li\s+class="grid__item[^"]*".*?>(.*?)</li>', page, re.S)
    if not total:
        main, = re.findall(r"<main\b[^>]*>(.*?)</main>", page, re.S)
        status, = re.findall(r'<p role="status">([^<]+)</p>', main)
        message = f"No results found for “{query}”. Check the spelling or use a different word or phrase."
        grids = re.findall(r'<ul\s+class="grid product-grid [^"]*"[^>]*>(.*?)</ul>', main, re.S)
        require(header[3] in (None, str(number)) and not cards and len(grids) == 1 and not grids[0].strip()
                and plain(status) == message and plain(main) == "Search results Search " + message
                and not next_link
                and not re.search(r'class="[^"]*(?:grid__item|price-item)|aria-label="Next page"', main, re.I),
                "Unconfirmed empty result")
        if number > 1:
            raise InputError("Page outside search results")
        return [], dict(query=query, total=0, page=1, pages=0, returned=0, page_size=SIZE,
                        next_page=None, paging_complete=True, skipped_positions=[], skipped_count=0, skipped=[],
                        availability_counts=None,
                        partial=False, note="No products listed. Stock unknown. " + NOTE, latest_data=None)
    pages = (total + SIZE - 1) // SIZE
    if number > pages:
        raise InputError(f"Only {pages} pages available for this search")
    active = re.findall(r'<a[^>]+aria-current="page"[^>]*>\s*([0-9]+)', page)
    require(int(header[3] or 1) == number and active == ([str(number)] if pages > 1 else [])
            and (number < pages or not next_link)
            and ('aria-label="Next page"' in page) == (number < pages)
            and ('aria-label="Previous page"' in page) == (number > 1), "Unexpected search pagination")
    expected = min(SIZE, total - (number - 1) * SIZE)
    require(len(cards) == page.count('class="grid__item') == expected, "Missing product cards")
    parsed, skipped = [], []
    for pos, markup in enumerate(cards, 1):
        try:
            parsed.append((pos, card(markup)))
        except ValueError:
            skipped.append(pos)
    counts = Counter(unquote(row["url"]) for _, row in parsed)
    rows = []
    for pos, row in parsed:
        if counts[unquote(row["url"])] > 1:
            skipped.append(pos)
        else:
            rows.append(row)
    require(rows, "No verified product cards")
    skipped.sort()
    names = []
    for pos in skipped:
        titles = {plain(t) for t in re.findall(r'<a\b[^>]*class="full-unstyled-link"[^>]*>(.*?)</a>',
                                               cards[pos - 1], re.S)}
        title = titles.pop() if len(titles) == 1 else None
        names.append(f"Position {pos}: {title or 'unknown product'}")
    return rows, dict(query=query, total=total, page=number, pages=pages, returned=len(rows), page_size=SIZE,
                      next_page=number + 1 if number < pages else None, paging_complete=number == pages,
                      skipped_positions=skipped, skipped_count=len(skipped), skipped=names, partial=bool(skipped),
                      availability_counts=availability_counts(page, total),
                      note=NOTE, latest_data=None)


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("query", help="e.g. CD1203 or a filter SKU")
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    url = SEARCH
    retry = None

    def metadata():
        return provenance(url, "Godfreys", licence="© Godfreys. No open licence stated.")

    try:
        args = parser.parse_args(argv)
        query = search_term(args.query)
        if not 1 <= args.page <= 250 or not re.fullmatch(r"[\w .+&/-]{1,90}", query) or not re.search(r"\w", query):
            raise InputError("Use a short model, SKU or search phrase and page 1–250")
        url += "?" + urlencode(dict(type="product", q=query, page=args.page))
        page = fetch_search(url)
        rows, info = parse(page, query, args.page)
        doc = result_envelope(rows, dict(metadata(), **info))
        code = 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        retry = exc.retry_after
        if isinstance(exc, nzfetch.Blocked):
            code, message = 4, f"network error: blocked: {exc}"
        elif isinstance(exc, (nzfetch.UnexpectedReply, nzfetch.ResponseTooLarge)):
            code, message = 6, f"Search page unavailable: {exc}"
        else:
            code, message = 5, f"network error: {exc}"
    except ValueError as exc:
        code, message = 6, f"Cannot verify Godfreys search: {exc}"
    if code:
        doc = error_envelope(code, message, metadata(), retry_after=retry)
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif code:
        print(f"Error: {message} ({url})", file=sys.stderr)
    else:
        meta = doc["meta"]
        print(url, meta["retrieved_at"], meta["note"])
        print(f"{len(rows)} of {meta['total']} • page {args.page}/{meta['pages']} • next {meta['next_page'] or 'none'}")
        if meta["availability_counts"]:
            print("All search results • In stock {in_stock} • Out of stock {out_of_stock}".format(
                **meta["availability_counts"]))
        if meta["partial"]:
            print("Partial. Skipped", meta["skipped_count"], *meta["skipped"], sep=" | ")
        for r in rows:
            sale = f" • Sale, was AUD {r['crossed_out_aud']}" if r["on_sale"] else ""
            label = r["availability_label"] or "Stock unknown"
            print(f"{r['title']} • AUD {r['price_aud']}{sale} • {label}")
            print(r["url"])
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
