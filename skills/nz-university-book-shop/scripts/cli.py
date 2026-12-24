#!/usr/bin/env python3
"""Read a University Book Shop Otago search page or listing."""
import argparse
from html import unescape
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page
import nzfetch
from provenance import provenance, result_envelope, error_envelope

HOST = "www.unibooks.co.nz"
BASE = "https://" + HOST
PRODUCT = BASE + "/index.php?route=product/product&product_id="
SEARCH = BASE + "/index.php?route=product/search&"
NOTE = ("NZD online prices. On order does not confirm stock. "
        "Quantities, delivery dates and listing update dates unknown.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(html):
    return " ".join(unescape(re.sub("<[^>]+>", " ", html)).split())


def one(pattern, body):
    values = re.findall(pattern, body, re.S)
    if len(values) != 1:
        raise ValueError("Missing or repeated listing field")
    return values[0]


def listing(block, ident, title, price, detail=False):
    title = clean(title)
    if not detail and "<" in price:
        price = one(r'<span class="price-new">([^<]*)</span>', price)
    amount = re.fullmatch(r"\$([0-9]{1,3}(?:,[0-9]{3})*|[0-9]+)\.([0-9]{2}) NZD", clean(price))
    availability = clean(one(r'Availability:\s*<label\b[^>]*>(.*?)</label>', block))
    if not amount or not title or not availability or "\ufffd" in title + availability:
        raise ValueError("Unrecognised price, title or availability")
    tags = "li" if detail else "p"
    authors = re.findall(f"<{tags}>Author:(.*?)</{tags}>", block, re.S)
    author = clean(authors[0]) if len(authors) == 1 else None
    numbers = re.findall(r"<li>ISBN:(.*?)</li>", block, re.S) if detail else []
    isbn = clean(numbers[0]) if len(numbers) == 1 else None
    return dict(product_id=ident, title=title, author=author or None, isbn=isbn or None,
                availability=availability, price_nzd=amount[1].replace(",", "") + "." + amount[2],
                url=PRODUCT + ident)


def book(body, ident):
    if "Product not found!" in empty_page.visible(body):
        raise Invalid("No listing found for this product ID")
    if one(r'<input type="hidden" name="product_id" value="([0-9]+)"', body) != ident:
        raise ValueError("Unexpected product ID")
    block = one(r'(<h1>.*?</h1>.*?)<div id="product">', body)
    row = listing(block, ident, one(r"<h1>(.*?)</h1>", block), one(r"<h2>(.*?)</h2>", block), True)
    return [row], dict(total=1, paging_complete=True, skipped=[])


def search(whole, query, page):
    body = re.sub(r"<!--.*?-->|<(script|style|template)\b[^>]*>.*?</\1>", "", whole, flags=re.I | re.S)
    heading = clean(one(r"<h1>(.*?)</h1>", body))
    if heading != "Search - " + query:
        raise ValueError("Unexpected search heading")
    blocks = body.split('<div class="product-thumb">')[1:]
    if not blocks:
        # The menus around the results have untidy markup, so check the results column when it is marked.
        column = re.search(r'<div id="content".*?(?=<column\b|<footer\b|</html>)', whole, re.S)
        empty_page.check(whole, region=column[0] if column else None, query=query,
                         notice="There is no product that matches the search criteria.")
        if re.search(r"product-thumb|product_id=|Showing [0-9]+ to [0-9]+ of [1-9][0-9]*", body):
            raise ValueError("Search count or cards disagree with empty notice")
        if page > 1:
            raise Invalid(f"No matches on page {page}")
        return [], dict(total=0, page=1, pages=0, first=0, last=0, next_page=None,
                        count_mismatch=False, card_count=0, paging_complete=True, skipped=[])
    first, last, total, pages = map(int, one(r"Showing (\d+) to (\d+) of (\d+) \((\d+) Pages\)", body))
    # The shop sometimes reports all zeroes alongside real first-page cards.
    zero_footer = page == 1 and first == last == total == pages == 0
    valid_range = (first == (page - 1) * 15 + 1 and first <= last == min(page * 15, total)
                   and pages == (total + 14) // 15)
    if not blocks or not (valid_range or zero_footer):
        raise ValueError("Unexpected search range or missing cards")
    mismatch = zero_footer or len(blocks) != last - first + 1
    if page >= pages:
        empty_page.no_next_page(whole)
    seen, skipped, rows = set(), [], []
    for pos, block in enumerate(blocks, first or 1):
        label = f"result #{pos}"
        try:
            card = block.split('<div class="button-group">', 1)[0]
            link, title = one(r'<h4><a href="([^"]+)">(.*?)</a></h4>', card)
            match = re.fullmatch(re.escape(PRODUCT) + r"([1-9][0-9]*)(?:&.*)?", unescape(link))
            if not match:
                raise ValueError("Unknown listing link")
            ident = match[1]
            label += f" (product {ident})"
            if ident in seen:
                raise ValueError("Repeated product")
            rows.append(listing(card, ident, title, one(r'<p class="price">(.*?)</p>', card)))
            seen.add(ident)
        except ValueError:
            skipped.append(label)
    if not rows:
        raise ValueError("No verifiable listings")
    return rows, dict(total=total, page=page, pages=pages, first=first, last=last,
                      next_page=page + 1 if page < pages else None,
                      count_mismatch=mismatch, card_count=len(blocks),
                      paging_complete=pages == 1 and not skipped and not mismatch, skipped=skipped)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="action", required=True)
    find = commands.add_parser("search", allow_abbrev=False)
    find.add_argument("query", help="title keywords or ISBN")
    find.add_argument("--page", type=int, default=1)
    item = commands.add_parser("book", allow_abbrev=False)
    item.add_argument("product_id", help="numeric product ID from search")
    for command in (find, item):
        command.add_argument("--json", action="store_true")
    url = BASE + "/"

    def meta():
        return provenance(url, "University Book Shop Otago", licence="No open licence identified.")

    try:
        args = parser.parse_args(argv)
        if args.action == "search":
            query = " ".join(args.query.split())
            if not any(c.isalnum() for c in query) or len(query) > 120 or not 1 <= args.page <= 1000:
                raise Invalid("Supply title or ISBN up to 120 characters and page 1 to 1000")
            url = SEARCH + urlencode(dict(search=query, page=args.page))
        else:
            if not re.fullmatch(r"[1-9][0-9]{0,8}", args.product_id):
                raise Invalid("Use the numeric product ID from search")
            url = PRODUCT + args.product_id
        body = nzfetch.fetch_text(url, allowed_hosts=[HOST], timeout=15, max_bytes=1_000_000, same_page=True)
        if "</html>" not in body:
            raise ValueError("Incomplete page")
        rows, info = (search(body, query, args.page) if args.action == "search"
                      else book(body, args.product_id))
        return result_envelope(rows, dict(meta(), **info, returned=len(rows),
                                          note=NOTE + (" No books listed for this search. Stock unknown." if not rows else ""),
                                          skipped_count=len(info["skipped"]), partial=bool(info["skipped"] or info.get("count_mismatch"))))
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if isinstance(exc, nzfetch.UnexpectedReply):
            code = 2 if "HTTP 404" in str(exc) else 6
        message = f"{exc}. Try a home connection." if code in (4, 5) else str(exc)
        return error_envelope(code, message, meta(), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Could not verify University Book Shop page ({exc})", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print("University Book Shop Otago • returned", info["returned"], "• shop total", info["total"])
        if "page" in info:
            print("Page", info["page"], "of", info["pages"] or "unknown")
        print(info["note"])
        if info.get("count_mismatch"):
            print("Partial, found", info["card_count"], "cards but the shop reports results",
                  info["first"], "to", info["last"])
        if info["skipped"]:
            print("Partial, skipped", info["skipped_count"], ", ".join(info["skipped"]))
        for row in data["results"]:
            print(row["title"], row["author"] or "author unknown", sep=" • ")
            if "page" not in info:
                print("ISBN", row["isbn"] or "unknown")
            print("NZD", row["price_nzd"], "•", row["availability"], "• ID", row["product_id"])
            print(row["url"])
        print(info["source_url"], "retrieved", info["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
