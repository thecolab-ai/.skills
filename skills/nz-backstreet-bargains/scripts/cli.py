#!/usr/bin/env python3
"""Read fabric prices and stock at Backstreet Bargains NZ."""
import argparse
from collections import Counter
from decimal import Decimal
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qsl, urlencode, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "www.backstreetbargains.co.nz"
BASE = "https://" + HOST + "/products"
HANDLE = r"[a-z0-9][a-z0-9-]{0,230}"
PAGE_SIZE = 30
HIDDEN = re.compile(r"<[^>]*(?:\bhidden\b|display\s*:\s*none|\bd-none\b|line-through)", re.I)


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def keywords(text):
    """Preserve meaningful hyphens and apostrophes before a plainer fallback."""
    text = unicodedata.normalize("NFKD", html.unescape(text))
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    text = re.sub("[-\u2010-\u2015\u2212]", "-", text)
    text = re.sub("[\u02bb\u02bc\u2018-\u201b\u2032\uff07]", "'", text)
    text = re.sub(r"""["\u201c-\u201f`]|(?<!\w)'|'(?!\w)""", "", text)
    literal = " ".join(text.split())
    plain = " ".join(literal.replace("'", "").replace("-", " ").split())
    if not plain or max(len(literal), len(plain)) > 100:
        raise InputError("Use a keyword up to 100 characters")
    return [literal] if literal == plain else [literal, plain]


def one(pattern, text):
    hit, = re.findall(pattern, text, re.S)
    return html.unescape(hit).strip()


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def verified(candidates, skipped):
    counts = Counter(key for key, _, _ in candidates)
    rows = []
    for key, label, row in candidates:
        if counts[key] > 1:
            skipped.append("duplicate " + label)
        else:
            rows.append(row)
    if not rows:
        raise ValueError("no verifiable rows")
    return rows, dict(partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)


def search(page, query, number):
    if ">No results found</h6>" in page:
        visible = re.sub(r"<!--.*?-->|<(script|style|template)\b[^>]*>.*?</\1>", "", page, flags=re.I | re.S)
        main, = re.findall(r"<main\b[^>]*>.*?</main>", visible, re.S)
        message = (r'<h6 class="plp-not-found-header[^"]*">No results found</h6>\s*'
                   r'<p class="plp-not-found-text">\s*We couldn’t find products for &#39;([^<>]+)&#39;[.]\s*'
                   r'<br class="d-lg-none">\s*Please try another search[.]\s*</p>')
        echo = one(message, main)
        # Exclude echoed keywords (including "next" or "error") from status checks.
        remaining = re.sub(message, "", main)
        # The mobile filter overlay follows the result area and has its own labels.
        results = remaining.split('<div id="filter-by-overlay"', 1)[0]
        controls = (r"FILTER BY price Less than \$\d+(?: \$\d+ - \$\d+)+ CLEAR ALL DONE "
                    r"SORT BY DEFAULT NEWEST FIRST PRICE \(HIGH - LOW\) PRICE \(LOW - HIGH\)")
        if (echo.casefold() != query.casefold() or main.count('data-hook="search_results"') != 1
                or clean(results) or (clean(remaining) and not re.fullmatch(controls, clean(remaining)))
                or HIDDEN.search(main.split('<div id="filter-by-overlay"', 1)[0])
                or re.search(r"""rel\s*=\s*["']next\b""", visible, re.I)
                or re.search(r"""[?&;](?:page|pgnum)=\d|product-component|id=["']product_|plp-results-text|"""
                             r"""/products/|aria-label=["']Next page""", remaining, re.I)):
            raise ValueError("Conflicting search results")
        return [], dict(total=0, page=1, next_page=None, paging_complete=True, skipped=[], skipped_count=0, partial=False)
    summary = one(r'<div class="plp-results-text [^"]*">([^<>]+)</div>', page)
    match = re.fullmatch(r"([0-9]+) RESULTS? FOR '(.+)'", summary)
    if not match or match[2].casefold() != query.casefold():
        raise ValueError("unknown result count or wrong search")
    total = int(match[1])
    start = (number - 1) * PAGE_SIZE
    if start >= total:
        raise InputError("No matching page. Check the keyword or page number.")
    pages = re.findall(r'<li class="page active page-item">\s*<a [^>]+>(\d+)</a>', page)
    if (total > PAGE_SIZE and not pages) or any(int(p) != number for p in pages):
        raise ValueError("wrong or missing page indicator")
    cards = page.split('<div id="product_')[1:]
    expected = min(total - start, PAGE_SIZE)
    more = start + expected < total
    if more != ('aria-label="Next page"' in page):
        raise ValueError("inconsistent next page")
    candidates, skipped = [], []
    for index, part in enumerate(cards, 1):
        card, end, _ = part.partition("</a>")
        label = f"card {index}"
        try:
            handle = one(r'href="/products/(' + HANDLE + r')"', card)
            label += " " + handle
            name = one(r'<div class="product-component-name"[^>]*>([^<]*)</div>', card)
            raw_price = one(r'<div class="product-component-price">(.*?)</div>', card)
            # The live price is plain text plus a unit comment. Stripping tags
            # would also turn a withdrawn price into a current one.
            price = " ".join(re.sub(r"<!--.*?-->", " ", raw_price, flags=re.S).split())
            amount = re.fullmatch(r"\$([0-9]+\.[0-9]{2}) per (metre|item|roll)", price)
            if not name or not end or not amount:
                raise ValueError
            row = dict(name=name, handle=handle, url=BASE + "/" + handle,
                       price_nzd=amount[1], per=amount[2])
            candidates.append((handle, label, row))
        except ValueError:
            skipped.append(label)
    if len(cards) > expected and len({key for key, _, _ in candidates}) > expected:
        raise ValueError("more products than expected")
    for number_missing in range(1, expected - len(cards) + 1):
        skipped.append(f"missing card {number_missing} on page {number}")
    rows, info = verified(candidates, skipped)
    return rows, dict(info, total=total, page=number, next_page=number + 1 if more else None, paging_complete=not more)


def specifications(page):
    # The short description can be truncated and duplicates the long one.
    page = re.sub(r"<!--.*?-->|<(script|style|template|s|strike|del)\b[^>]*>.*?</\1>",
                  "<span hidden></span>", page, flags=re.I | re.S)
    blocks = re.findall(r'<div id="product-description-long"[^>]*>(.*?)</div>', page, re.S)
    if len(blocks) != 1:
        return []
    lines = []
    for paragraph in re.findall(r"<p\b[^>]*>.*?</p>", blocks[0], re.S):
        if HIDDEN.search(paragraph):
            continue
        line = clean(paragraph)
        if ("$" not in line and re.match(
                r"(?:(?:product )?composition|(?:fabric )?(?:weight|width)|length|stretch|opacity)\b", line, re.I)):
            lines.append(line)
    return lines


def product(page, url):
    if one(r'<meta property="og:url" content="([^"]+)"', page) != url:
        raise ValueError("wrong product returned")
    name = one(r'<meta property="og:title" content="([^"]+)"', page)
    block = one(r'<div id="product-price"[^>]*>(.*?)</div>', page)
    unit = clean(block)
    if not name or unit not in ("per metre", "per item", "per roll") or 'content="NZD"' not in block:
        raise ValueError("missing name, price unit or currency")
    minimum = one(r'<div class="d-inline-flex quantity-select">\s*(?:<span>)?([^<]*)', page)
    if minimum and not minimum.startswith("minimum order "):
        raise ValueError("unexpected minimum order")
    variants = json.loads(one(r'data-variants="([^"]+)"', page))
    if not isinstance(variants, list) or not variants:
        raise ValueError("missing product options")
    candidates, skipped = [], []
    for index, variant in enumerate(variants, 1):
        label = f"option {index}"
        try:
            options = variant["option_values"]
            if not isinstance(options, list):
                raise ValueError
            if not options and len(variants) > 1:
                if variant["purchasable"] is not False:
                    raise ValueError
                continue
            labels = [v["presentation"].strip() for v in options]
            label += " " + (", ".join(labels) or "default")
            price = variant["price"]
            if not re.fullmatch(r"[0-9]{1,12}(?:\.[0-9]{1,2})?", price["amount"]):
                raise ValueError
            amount = format(Decimal(price["amount"]), ".2f")
            if (not all(labels) or price["currency"] != "NZD" or variant["display_price"] != "$" + amount
                    or any(type(variant[k]) is not bool for k in ("in_stock", "backorderable", "purchasable"))):
                raise ValueError
            row = dict(name=name, options=labels, price_nzd=amount, per=unit[4:], minimum_order=minimum or None,
                       in_stock=variant["in_stock"], backorderable=variant["backorderable"],
                       purchasable=variant["purchasable"], url=url)
            candidates.append((tuple(labels), label, row))
        except (ValueError, KeyError, TypeError, AttributeError):
            skipped.append(label)
    rows, info = verified(candidates, skipped)
    return rows, dict(info, total=len(rows) + len(skipped), paging_complete=True,
                      specifications=specifications(page))


def fetch_reply(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], timeout=12, max_bytes=2_000_000)
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != HOST or actual.port not in (None, 443)
            or actual.path.removesuffix("/") != requested.path.removesuffix("/")
            or sorted(parse_qsl(actual.query, keep_blank_values=True, errors="strict"))
            != sorted(parse_qsl(requested.query, keep_blank_values=True, errors="strict"))):
        raise ValueError("Redirect changed the requested page or search parameters")
    return body.decode("utf-8", "replace")


def complete_page(url):
    page = fetch_reply(url)
    if "</html>" not in page:
        raise ValueError("incomplete page")
    return page


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True)
    listing = sub.add_parser("search", allow_abbrev=False)
    listing.add_argument("keyword")
    listing.add_argument("--page", type=int, default=1)
    detail = sub.add_parser("product", allow_abbrev=False)
    detail.add_argument("handle")
    for command in (listing, detail):
        command.add_argument("--json", action="store_true")
    url = BASE

    def meta():
        return provenance(url, "Backstreet Bargains", licence="© Backstreet Bargains. All rights reserved.")

    try:
        args = parser.parse_args(argv)
        if args.command == "search":
            if not 1 <= args.page <= 1000:
                raise InputError("Use a page from 1 to 1000")
            terms = keywords(args.keyword)
            query = terms[0]
            # A page past the end looks identical to an empty catalogue.
            # Only page one can tell us whether to switch spelling.
            number = 1 if len(terms) > 1 else args.page
            url = BASE + "?" + urlencode(dict(keywords=query, page=number))
            rows, info = search(complete_page(url), query, number)
            if not rows and len(terms) > 1:
                query = terms[1]
            elif number != args.page and (args.page - 1) * PAGE_SIZE >= info["total"]:
                raise InputError("Page outside search results")
            if number != args.page or query != terms[0]:
                url = BASE + "?" + urlencode(dict(keywords=query, page=args.page))
                rows, info = search(complete_page(url), query, args.page)
            if not rows and args.page > 1:
                raise InputError("Page outside search results")
        else:
            if not re.fullmatch(HANDLE, args.handle):
                raise InputError("Use the product handle from search")
            url += "/" + args.handle
            page = complete_page(url)
            rows, info = product(page, url)
        return result_envelope(rows, dict(meta(), **info, returned=len(rows), updated_at=None,
                               note="No products listed. Availability unknown." if not rows else "Undated online listings. No quantity guarantee. Delivery excluded."))
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), meta(), retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Could not verify fabric listing ({exc})", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print(f"{info['returned']} of {info['total']}. {info['note']}")
        if info["partial"]:
            print("Partial. Skipped", info["skipped_count"], *info["skipped"])
        if "page" in info:
            print("Page", info["page"], "• Next", info["next_page"] or "none")
        for line in info.get("specifications", []):
            print(line)
        for r in data["results"]:
            print(r["name"], "• NZD", r["price_nzd"], "per", r["per"])
            if "handle" in r:
                print(" ", r["handle"])
            else:
                print(" ", ", ".join(r["options"]) or "Default", "•", r["minimum_order"] or "minimum unknown")
                print("  In stock", r["in_stock"], "• Backorderable", r["backorderable"], "• Purchasable", r["purchasable"])
            print(" ", r["url"])
        print(info["source_url"], "retrieved", info["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
