#!/usr/bin/env python3
"""Read the Solander Gourmet Seafood category grid."""
import argparse
from decimal import Decimal
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qsl, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import unicodedata
import nzfetch  # noqa: E402


HOST = "www.gourmetseafood.co.nz"
BASE = "https://" + HOST + "/"
OWNER = "Solander Gourmet Seafood"
LICENCE = "Solander Gourmet Seafood. No open licence identified."
WEEK = "fresh-this-week"
WEEK_TITLE = "Fresh Fish Available This Week"
CATEGORIES = ("fresh-fish", WEEK, "frozen-fish", "shellfish", "crustaceans", "weekly-specials")
MONEY = r"\$[0-9]+\.[0-9]{2}"
NOTE = ("NZD assumed. Undated online listings. No stock label means unknown. "
        "As-low-as amounts may have conditions. No confirmation of price, inventory or delivery.")


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    # Compare decoded pairs including repeats, allowing reordered or re-encoded parameters.
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.netloc.lower().removesuffix(":443") != expected.netloc
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or sorted(parse_qsl(actual.query, keep_blank_values=True, errors="strict"))
            != sorted(parse_qsl(expected.query, keep_blank_values=True, errors="strict"))):
        raise ValueError("Redirect changed the source or request parameters")
    return body.decode("utf-8", "replace")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def category_url(category):
    path = "fresh-fish/fresh-fish-available-today" if category == WEEK else category
    return BASE + path


def url(category):
    return category_url(category) + "?product_list_limit=all"


def matches(name, query):
    text = plain(name)
    if query in text:
        return True
    # Keep sizes like 1.2kg and 31/40 intact in reordered queries.
    # A decimal point between digits is not a word boundary.
    words = query.split()
    return len(words) > 1 and all(
        re.search(r"(?<!\w)(?<!\d\.)" + re.escape(word) + r"(?!\w)(?!\.\d)", text)
        for word in words)


def product(block):
    (link, raw), = re.findall(r'<a class="product-item-link"\s+href="([^"]+)"[^>]*>(.*?)</a>', block, re.S)
    name = clean(raw)
    if not name or not re.fullmatch(re.escape(BASE) + r"[A-Za-z0-9-]+", link):
        raise ValueError("unrecognised product or link")
    if "�" in clean(block) or re.search(r"<(?:s|strike|del)\b|line-through", block, re.I):
        raise ValueError("damaged or struck listing")
    box, = re.findall(r'<div class="price-box price-final_price"[^>]*>(.*?)</div>', block, re.S)
    prices = re.fullmatch(rf"(Special Price )?({MONEY})(?: Regular Price ({MONEY}))?"
                          rf"(?: As low as ({MONEY}))?", clean(box))
    if not prices or bool(prices[1]) != bool(prices[3]):
        raise ValueError("unexpected price labels")
    _, price, regular, minimum = prices.groups()
    amounts = re.findall(r'data-price-amount="([0-9]+(?:\.[0-9]+)?)"\s+data-price-type="([^"]*)"', box)
    expected = [(Decimal(p[1:]), label) for p, label in
                [(price, "finalPrice"), (regular, "oldPrice"), (minimum, "")] if p]
    if [(Decimal(v), label) for v, label in amounts] != expected:
        raise ValueError("visible and embedded prices differ")
    weights = re.findall(r'<div class="price-per-weight">(.*?)</div>', block, re.S)
    if len(weights) > 1 or (weights and not clean(weights[0])):
        raise ValueError("ambiguous weight")
    stock = [clean(s) for s in re.findall(r'<div class="stock [^"]*">(.*?)</div>', block, re.S)]
    if (len(stock) > 1 or (stock and not stock[0])
            or ("out of stock" in clean(block).casefold() and not stock)):
        raise ValueError("ambiguous stock display")
    return dict(name=name, product_url=link, price=price, regular_price=regular, as_low_as=minimum,
                weight_label=clean(weights[0]) if weights else None, stock_label=stock[0] if stock else None)


def parse(page, category):
    page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.I | re.S)
    if (f'rel="canonical" href="{category_url(category)}"' not in page or "</html>" not in page
            or re.search(r"""rel\s*=\s*(?:["'][^"']*\bnext\b|next\b)|class="action\s+next|[?&]p=\d""", page, re.I)):
        raise ValueError("Wrong category, incomplete page or unexpected pagination")

    if category == WEEK:
        # The URL says "today". Only the heading establishes the weekly scope.
        titles = re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.I | re.S)
        if len(titles) != 1 or clean(titles[0]).casefold() != WEEK_TITLE.casefold():
            raise ValueError("Cannot verify the weekly fresh fish heading")

    if re.search(r'class="message error|temporarily unavailable|unable to load|failed to load|maintenance',
                 page, re.I):
        raise ValueError("Store reports a problem loading the category")

    def empty_category():
        # An unpopulated client template also uses the product link class.
        template = '<a data-bind="attr: { href: product_url }" class="product-item-link">'
        if re.search(r'product-item-link|class="(?:item product|price")|unavailable', page.replace(template, ""), re.I):
            raise ValueError("Empty category conflicts with page contents")
        return [], dict(total=0, category=category, currency="NZD", data_date=None,
                        note=NOTE + " No products listed. Stock and prices unknown.",
                        skipped=[], skipped_count=0, warnings=[], partial=False, paging_complete=True)

    if 'class="message info empty"' in page:
        main, = re.findall(r'<main id="maincontent" class="page-main">(.*?)</main>', page, re.S)
        message, = re.findall(r'<div class="message info empty">\s*<div>([^<]*)</div>\s*</div>', main)
        if ("\ufffd" in main or clean(message) != "We can't find products matching the selection."
                or re.search(r'class="(?:toolbar-amount|products )', page, re.I)):
            raise ValueError("Unverified empty product category")
        return empty_category()
    toolbar, = re.findall(r'<p class="toolbar-amount"[^>]*>(.*?)</p>', page, re.S)
    count = re.fullmatch(r"(\d+) Items?", clean(toolbar))
    if not count:
        raise ValueError("Cannot verify full category count")
    total = int(count[1])
    grid, = re.findall(r'<ol class="products list items product-items">(.*?)</ol>', page, re.S)
    prefix, *chunks = grid.split('<li class="item product product-item">')
    rows, skipped, warnings = [], [], []
    if prefix.strip() or len(chunks) != total:
        raise ValueError("Card count differs from published total")
    if total == 0 and not grid.strip():
        return empty_category()
    for pos, part in enumerate(chunks, 1):
        block, end, tail = part.partition("</li>")
        if tail.strip():
            raise ValueError("Unexpected content between cards")
        try:
            if not end:
                raise ValueError("incomplete card")
            rows.append(product(block))
        except ValueError as exc:
            name = re.search(r'<a class="product-item-link"[^>]*>(.*?)</a>', block, re.S)
            if not name:
                name = re.search(r'<a [^>]*href="[^"]+"[^>]*>([^<>]+)</a>', block)
            skipped.append(f"card {pos} {clean(name[1]) if name else 'unknown'}: {exc}")
    if not rows:
        raise ValueError("No verifiable prices. Category may be empty or changed.")
    links = set()
    for row in rows:
        if row["product_url"] in links:
            warnings.append(f"Repeated product: {row['name']}")
        links.add(row["product_url"])
    return rows, dict(total=total, category=category, currency="NZD", note=NOTE, data_date=None,
                      skipped=skipped, skipped_count=len(skipped), warnings=warnings,
                      partial=bool(skipped or warnings), paging_complete=len(chunks) == total)


def fetch(category):
    page = fetch_text(url(category), allowed_hosts={HOST}, timeout=18, max_bytes=3000000)
    return parse(page, category)


def render(meta, results):
    print(f"{LICENCE}\n{meta['source_url']} retrieved {meta['retrieved_at']}\n{meta['note']}")
    print(f"{len(results)} matches, {meta['total']} published items")
    if meta["partial"]:
        print(f"Partial results, {meta['skipped_count']} skipped", *meta["skipped"], *meta["warnings"], sep="\n")
    for row in results:
        print(row["name"], row["price"], row["weight_label"] or "see product name for unit",
              row["stock_label"] or "stock unknown", sep=" | ")
        if row["regular_price"]:
            print("Regular price", row["regular_price"])
        if row["as_low_as"]:
            print("As low as", row["as_low_as"])
        print(row["product_url"])


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    machine = "--json" in argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("category", choices=CATEGORIES)
    parser.add_argument("--search", help="Product name substring or words in any order")
    parser.add_argument("--json", action="store_true")
    source = url("fresh-fish")
    meta = None
    try:
        args = parser.parse_args(argv)
        source = url(args.category)
        query = plain(args.search)
        if args.search is not None and not any(c.isalnum() or c in "&/().," for c in query):
            raise InputError("Supply a product name")
        rows, info = fetch(args.category)
        results = [r for r in rows if matches(r["name"], query)]
        if args.category == WEEK:
            info["note"] = WEEK_TITLE + " listing. " + info["note"]
        meta = provenance(source, OWNER, licence=LICENCE)
        meta.update(info, returned=len(results))
        if not results and info["partial"]:
            details = ", ".join(info["skipped"] + info["warnings"])
            raise ValueError(f"Incomplete category. Missing products may match. {details}")
    except (ValueError, nzfetch.FetchError) as exc:
        if isinstance(exc, InputError):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError) and not str(exc).startswith("invalid JSON"):
            code = 5
        else:
            code = 6
        message = ("network error: " if code in (4, 5) else "") + str(exc)
        err = error_envelope(code, message, meta or provenance(source, OWNER),
                             retry_after=getattr(exc, "retry_after", None))
        if machine:
            print(json.dumps(err, ensure_ascii=False))
        else:
            print(message, file=sys.stderr)
        return code
    if machine:
        print(json.dumps(result_envelope(results, meta), ensure_ascii=False))
    else:
        render(meta, results)
    return 0


if __name__ == "__main__":
    sys.exit(main())
