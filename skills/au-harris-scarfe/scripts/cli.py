#!/usr/bin/env python3
"""Read first-page Harris Scarfe price labels for a product search."""
import argparse
from decimal import Decimal
from html import unescape
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qs, urlencode, urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from source_markup import visible_html

HOST = "www.harrisscarfe.com.au"
ROOT = "https://" + HOST + "/en-au/"
SEARCH = ROOT + "search/"
TERMS = "Personal non-commercial use only. Harris Scarfe website terms apply."
CARD = 'data-component="product/productCard"'


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], max_bytes=3_000_000, timeout=16)
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != requested.scheme or actual.netloc.lower().removesuffix(":443") != requested.netloc
            or actual.path.removesuffix("/") != requested.path.removesuffix("/")
            or parse_qs(actual.query, keep_blank_values=True) != parse_qs(requested.query, keep_blank_values=True)):
        raise Invalid("The search redirected to a different page. Try a more specific product phrase.")
    return body.decode("utf-8")


def one(pattern, text):
    matches = re.findall(pattern, text, re.S)
    if len(matches) != 1:
        raise ValueError("missing or repeated search field")
    return matches[0]


def plain(value):
    return " ".join(unescape(re.sub("<[^>]+>", " ", value)).split())


def keywords(text):
    # The search engine can interpret even a macron as a different product.
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    text = re.sub(r"""["'`ʻʼ‘-‟′-‶＇]""", "", text)
    return " ".join(re.sub("[‐-―−]", " ", text).split())


def price(value, prefix):
    match = re.fullmatch(re.escape(prefix) + r"\$([0-9][0-9,]*(?:\.\d{2})?)"
                         r"(?:\s*-\s*\$([0-9][0-9,]*(?:\.\d{2})?))?", value)
    if not match:
        raise ValueError("unexpected price label")
    low, high = match.groups()
    for amount in (low, high or low):
        if not re.fullmatch(r"(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d{2})?", amount):
            raise ValueError("bad AUD amount")
    if not 0 < Decimal(low.replace(",", "")) <= Decimal((high or low).replace(",", "")):
        raise ValueError("unexpected price range")
    return value[len(prefix):]


def listing(block):
    card, marker, structured = block.partition('class="google-price"')
    if not marker or set(re.findall(r'<meta itemprop="priceCurrency" content="([^"]+)"', structured)) != {"AUD"}:
        raise ValueError("missing or unexpected currency")
    code = one(r'data-product-id="([A-Za-z0-9_-]+)"', card)
    url = unescape(one(r'data-product-url="([^"]+)"', card))
    if not re.fullmatch(re.escape(ROOT) + r"p/[\w-]+/" + re.escape(code) + r"(?:-[\w-]+)?", url):
        raise ValueError("unexpected product link or code")
    title = plain(one(r'<div itemprop="name"[^>]*>(.*?)</div>', card))
    if not title:
        raise ValueError("missing product title")
    labels = []
    for kind, value in re.findall(r'<p class="price (price-[^"]+)">(.*?)</p>', card, re.S):
        if kind.strip() in ("price-now", "price-vip", "price-regular") and re.search(r"<(?:s|strike|del)\b", value, re.I):
            raise ValueError("withdrawn price")
        labels.append((kind.strip(), plain(value)))
    kinds = [k for k, _ in labels]
    if len(labels) != card.count('class="price '):
        raise ValueError("unparsed price label")
    sale = friends = None
    if kinds == ["price-was", "price-now"]:
        full = price(labels[0][1], "Full Price ")
        sale = price(labels[1][1], "")
    elif kinds == ["price-standard", "price-vip"]:
        full = price(labels[0][1], "Full Price ")
        friends = price(labels[1][1], "FRIENDS ")
    elif kinds == ["price-regular"]:
        full = price(labels[0][1], "")
    else:
        raise ValueError(f"unsupported price combination for {code}")
    badges = re.findall(r'<span class="overlay-text">(.*?)</span>', card, re.S)
    online_only = any(plain(label) == "ONLINE ONLY" for label in badges)
    return dict(name=title, product_code=code, url=url, full_aud=full, sale_aud=sale, friends_aud=friends,
                online_only_label=online_only)


class SearchInputs(HTMLParser):
    """Check all searchQuery inputs regardless of quoting or attribute order."""

    def __init__(self):
        super().__init__()
        self.echoes = []

    def handle_starttag(self, tag, attrs):
        if tag != "input" or ("id", "searchQuery") not in attrs:
            return
        fields = dict(attrs)
        if fields.get("name") != "text" or len(fields) != len(attrs):
            raise ValueError("ambiguous search input")
        self.echoes.append(fields.get("value"))


def parse(page, query):
    if "</html>" not in page:
        raise ValueError("incomplete page")
    metadata = visible_html(page, keep_scripts=True)
    total = int(one(r"'search-results'\s*:\s*(\d+)(?=\s*[,}])", metadata))
    page = visible_html(page, prices=True)
    inputs = SearchInputs()
    inputs.feed(page)
    inputs.close()
    echoes = inputs.echoes
    if echoes and echoes != [query]:
        raise ValueError("conflicting search query")
    if total == 0:
        # Current pages echo the full phrase in the description and split
        # keywords on commas. Older pages only echoed the keywords.
        message = r'<div class="search-term">\s*We were unable to find any results for your search\.</div>'
        if "og:description" in page:
            description = one(r'<meta property="og:description" content="([^"]+)"', page)
            confirmed = (unescape(description) == f"Search results for {query} on Harris Scarfe"
                         and re.search(r'<div class="container product-listing-container search-empty">.*?'
                                       + message + r'.*?<div class="search-returned">\s*</div>', page, re.S))
        else:
            keywords = one(r'<meta name="keywords" content="([^"]+)"', page)
            confirmed = (unescape(keywords) == query and "search-returned" not in page
                         and re.search(message, page))
        without_meta = re.sub(r"<meta\b[^>]*>", "", page, flags=re.I)
        if not confirmed or re.search(
                r"""data-product-id=|productCard|facet-count|data-total-page-count|"""
                r"""rel\s*=\s*['"]?next\b|[?&]page=|unavailable|unable to load|"""
                r"(?:under|scheduled|down for) maintenance|\ufffd", without_meta, re.I):
            raise ValueError("Unverified empty search")
        return [], 0, 1, []
    count = one(r'PRODUCTS<span class="facet-count">\(([\d,]+)\)</span>', page)
    size = int(one(r'name="pageSize" value="(\d+)"', page))
    if not echoes or total != int(count.replace(",", "")) or not total or not 1 <= size <= 100:
        raise ValueError("unexpected search query or count")
    pages = (total + size - 1) // size
    if pages > 1 or 'data-total-page-count=' in page:
        last, current = one(r'data-total-page-count="(\d+)" data-current-page="(\d+)"', page)
        if int(last) != pages or current != "0":
            raise ValueError("unexpected search pagination")
    blocks = page.split(CARD)[1:]
    if len(blocks) != min(size, total):
        raise ValueError("Missing product cards")
    rows, skipped, seen = [], [], set()
    for pos, block in enumerate(blocks, 1):
        try:
            row = listing(block)
            if row["product_code"] in seen:
                raise ValueError("Repeated listing")
            seen.add(row["product_code"])
            rows.append(row)
        except ValueError as exc:
            names = re.findall(r'<div itemprop="name"[^>]*>(.*?)</div>', block, re.S)
            codes = re.findall(r'data-product-id="([A-Za-z0-9_-]+)"', block)
            name = plain(names[0]) if len(names) == 1 else ""
            code = codes[0] if len(codes) == 1 else ""
            label = " ".join(filter(None, (name, code)))
            skipped.append(f"Card {pos} {label} ({exc})")
    if not rows:
        raise ValueError("No readable product cards")
    return rows, total, pages, skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("query", help="product keywords")
    parser.add_argument("--literal", action="store_true", help="preserve the original spelling and punctuation")
    parser.add_argument("--json", action="store_true")
    url = SEARCH

    def meta():
        return provenance(url, "Harris Scarfe", licence=TERMS)

    try:
        args = parser.parse_args(argv)
        original = args.query.strip()
        query = original if args.literal else keywords(original)
        if not query or max(len(original), len(query)) > 100:
            raise Invalid("enter 1–100 characters")
        url = SEARCH + "?" + urlencode({"text": query})
        rows, total, pages, skipped = parse(fetch(url), query)
        info = dict(meta(), total=total, returned=len(rows), page=1, pages=pages,
                    paging_complete=pages == 1, currency="AUD",
                    scope="First search page only. FRIENDS prices require membership. "
                          "Undated listing prices. Exact variant prices and stock unknown.")
        if query != original:
            info["scope"] += f" Searched for {query!r}. Use --literal to preserve the original phrase."
        if not total:
            info["scope"] = "No products listed. " + info["scope"]
        info.update(skipped=skipped, skipped_count=len(skipped), partial=bool(skipped or pages > 1))
        if skipped:
            info["scope"] += f" Partial page. Skipped {len(skipped)}: " + ", ".join(skipped)
        return result_envelope(rows, info)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), meta(), retry_after=getattr(exc, "retry_after", None))
    except ValueError as exc:
        return error_envelope(6, f"Could not verify search results ({exc})", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        print(f"AUD • {m['returned']} of {m['total']} • page 1 of {m['pages']}. {m['scope']}")
        for row in data["results"]:
            prices = ["Full " + row["full_aud"]]
            if row["sale_aud"]:
                prices.append("Sale " + row["sale_aud"])
            if row["friends_aud"]:
                prices.append("FRIENDS " + row["friends_aud"])
            if row["online_only_label"]:
                prices.append("ONLINE ONLY")
            print(row["name"], *prices, sep=" | ")
            print(row["url"])
        print(TERMS)
        print(m["source_url"], "retrieved", m["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
