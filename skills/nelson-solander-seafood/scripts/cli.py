#!/usr/bin/env python3
"""Read the Solander Gourmet Seafood category grid."""
import argparse
from decimal import Decimal
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import unicodedata
import nzfetch  # noqa: E402


HOST = "www.gourmetseafood.co.nz"
BASE = "https://" + HOST + "/"
OWNER = "Solander Gourmet Seafood"
LICENCE = "Solander Gourmet Seafood. No open licence identified."
CATEGORIES = ("fresh-fish", "frozen-fish", "shellfish", "crustaceans", "weekly-specials")
MONEY = r"\$[0-9]+\.[0-9]{2}"
NOTE = ("NZD assumed. Undated online listings. No stock label means unknown. "
        "As-low-as amounts may have conditions. No confirmation of price, inventory or delivery.")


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


def url(category):
    return BASE + category + "?product_list_limit=all"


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
    page = re.sub(r"<!--.*?-->|<(script|style|form)\b.*?</\1>", "", page, flags=re.I | re.S)
    if (f'rel="canonical" href="{BASE}{category}"' not in page or "</html>" not in page
            or re.search(r'rel=["\x27]next|class="action\s+next|[?&]p=\d', page, re.I)):
        raise ValueError("Wrong category, incomplete page or unexpected pagination")
    toolbar, = re.findall(r'<p class="toolbar-amount"[^>]*>(.*?)</p>', page, re.S)
    count = re.fullmatch(r"(\d+) Items?", clean(toolbar))
    if not count:
        raise ValueError("Cannot verify full category count")
    total = int(count[1])
    grid, = re.findall(r'<ol class="products list items product-items">(.*?)</ol>', page, re.S)
    chunks = grid.split('<li class="item product product-item">')[1:]
    rows, skipped, warnings = [], [], []
    if len(chunks) != total or grid.count('class="product-item-link"') != total:
        warnings.append("Card count differs from published total")
    for pos, part in enumerate(chunks, 1):
        block, end, _ = part.partition("</li>")
        try:
            if not end:
                raise ValueError("incomplete card")
            rows.append(product(block))
        except ValueError as exc:
            name = re.search(r'<a class="product-item-link"[^>]*>(.*?)</a>', block, re.S)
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
    return parse(nzfetch.fetch_text(url(category), allowed_hosts={HOST},
                                    timeout=18, max_bytes=3000000), category)


def render(meta, results):
    print(f"{LICENCE}\n{meta['source_url']} retrieved {meta['retrieved_at']}\n{NOTE}")
    print(f"{len(results)} matches, {meta['total']} published items")
    if meta["partial"]:
        print("Partial results", *meta["skipped"], *meta["warnings"], sep="\n")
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
    parser.add_argument("--search", help="Case-insensitive product name substring")
    parser.add_argument("--json", action="store_true")
    source = url("fresh-fish")
    try:
        args = parser.parse_args(argv)
        source = url(args.category)
        query = plain(args.search)
        if args.search is not None and not query:
            raise InputError("Supply a product name")
        rows, info = fetch(args.category)
        results = [r for r in rows if query in plain(r["name"])]
        meta = provenance(source, OWNER, licence=LICENCE)
        meta.update(info, returned=len(results))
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
        err = error_envelope(code, message, provenance(source, OWNER), retry_after=getattr(exc, "retry_after", None))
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
