#!/usr/bin/env python3
"""Read Unity Books NZ cover links or a single product page."""
import argparse
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "www.unitybooks.co.nz"
BASE = "https://" + HOST
PRODUCT = BASE + "/products/"
HANDLE = re.compile(r"[a-z0-9][a-z0-9_-]{0,249}")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text, *, handle=False):
    """Fold typography while preserving each dash in a product handle."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    text = re.sub("[-\u2010-\u2015\u2212]", "-" if handle else " ", text).casefold()
    return text if handle else " ".join(text.split())


class CoverGrid(HTMLParser):
    """Match the image and link within each Shopify product div."""

    def __init__(self):
        super().__init__()
        self.depth = 0
        self.cards = []

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "div":
            if self.depth:
                self.depth += 1
            elif (attributes.get("id") or "").startswith("gid://shopify/Product/"):
                self.depth = 1
                self.product = attributes["id"].removeprefix("gid://shopify/Product/")
                self.title = ""
                self.handles = set()
        if self.depth and tag == "img":
            self.title = (attributes.get("alt") or "").strip()
        if self.depth and tag == "a":
            href = attributes.get("href") or ""
            if href.startswith("/products/"):
                self.handles.add(href.removeprefix("/products/"))

    def handle_endtag(self, tag):
        if tag != "div" or not self.depth:
            return
        self.depth -= 1
        if not self.depth:
            self.cards.append((self.product, self.title, self.handles))

    def verified(self, skipped):
        # The same product can occur in both responsive layouts. Quarantine
        # contradictory links and titles without dropping unrelated editions.
        links, titles = {}, {}
        for product, title, handles in self.cards:
            if not re.fullmatch(r"[0-9]+", product):
                continue
            links.setdefault(product, set()).update(handles)
            for handle in handles:
                if plain(title):
                    titles.setdefault(handle, set()).add(plain(title))
        books = {}
        for pos, (product, title, handles) in enumerate(self.cards, 1):
            handle = next(iter(handles)) if len(handles) == 1 else None
            if product not in links:
                reason = "invalid product ID"
            elif len(links[product]) > 1:
                reason = "conflicting product links"
            elif not plain(title) or not HANDLE.fullmatch(handle or ""):
                reason = "incomplete cover"
            elif len(titles[handle]) != 1:
                reason = "conflicting titles"
            else:
                books.setdefault(handle, title)
                continue
            skipped.append(dict(card=pos, product_id=product, title=title, handle=handle, reason=reason))
        return books


def covers(main, skipped=None):
    grid = CoverGrid()
    grid.feed(main)
    grid.close()
    if not grid.cards and not grid.depth:
        visible = re.sub(r"<!--.*?-->|<script\b[^>]*>.*?</script>", "", main, flags=re.I | re.S)
        # Both responsive versions of the cover grid must be present and empty.
        if (re.search(r">What&#x27;s New</button>.*?>Top Sellers</button>\s*</div>\s*"
                      r'<div class="mt-8 hidden grid-cols-3 [^>]+>\s*</div>\s*'
                      r'<div class="mt-5 grid grid-cols-2 [^>]+>\s*</div>', visible, re.S)
                and not re.search(r"unavailable|unable to load|service outage|maintenance|something went wrong|"
                                  r"failed to load|/products/|gid://shopify/Product/", visible, re.I)):
            return []
    books = grid.verified(skipped if skipped is not None else [])
    if grid.depth or not books:
        raise ValueError("missing or truncated cover grid")
    return [dict(title=t, handle=h, url=PRODUCT + h) for h, t in books.items()]


def field(main, pattern, label):
    values = re.findall(pattern, main)
    if len(values) != 1 or not values[0].strip():
        raise ValueError(f"missing or ambiguous {label}")
    return html.unescape(values[0]).strip()


def edition(main, page):
    def detail(label, *, optional=False):
        heading = rf"<span\b[^>]*>{label}</span>"
        count = len(re.findall(heading, main))
        if optional and not count:
            return None
        if count != 1:
            raise ValueError(f"missing or ambiguous {label}")
        return field(main, heading + r"\s*<p\b[^>]*>([^<]*)</p>", label)

    def stock(code):
        return field(main, rf"<p>{code}\s*<span\b[^>]*>([^<]*)</span></p>", code)

    def extra(label):
        # A broken additional detail must not suppress a verified stock lookup.
        try:
            return detail(label, optional=True)
        except ValueError:
            return None

    if r'\"currencyCode\",\"NZD\"' not in page:
        raise ValueError("NZD currency marker missing")
    prices = re.sub(r"<(s|strike|del)\b[^>]*>.*?</\1>", "", main, flags=re.I | re.S)
    isbn = detail("ISBN:")
    if not re.fullmatch(r"(?:[0-9]{13}|[0-9]{9}[0-9X])", isbn):
        raise ValueError("unexpected ISBN")
    bylines = list(re.finditer(r"<h2\b[^>]*>by\s+(.*?)</h2>", main, re.S))
    byline = None
    if len(bylines) == 1 and not re.search(
            r"<(?:s|strike|del)\b|line-through|display\s*:\s*none|\bhidden\b", bylines[0][0], re.I):
        byline = " ".join(html.unescape(re.sub(r"<[^>]*>", "", bylines[0][1])).split()) or None
    return dict(title=field(main, r"<h1\b[^>]*>([^<]*)</h1>", "title"),
                byline=byline, publisher=extra("Publisher"), pages=extra("Pages:"),
                isbn=isbn, format=detail("Format", optional=True), published=detail("Published:", optional=True),
                price_nzd=field(prices, r"<span>\$([0-9]+\.[0-9]{2})</span>", "price"),
                auckland=stock("AUCK"), wellington=stock("WGTN"))


def read(url, skipped=None):
    data, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], timeout=10,
                                         max_bytes=3_000_000, accept="text/html")
    if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("unexpected page redirect")
    page = re.sub(r"<!--.*?-->", "", data.decode("utf-8"), flags=re.S)
    start = re.search(r"<main\b[^>]*>", page)
    if not start or "</main>" not in page or "</html>" not in page:
        raise ValueError("missing or truncated page")
    main = page[start.end():page.index("</main>")]
    if re.search(r"""\srel\s*=\s*(?:next\b|["']\s*(?:[^"'\s]+\s+)*next(?=["'\s]))""", page, re.I):
        raise ValueError("unexpected pagination")
    if url == BASE + "/":
        return covers(main, skipped)
    return [dict(edition(main, page), url=url)]


def lookup(argv):
    parser = Parser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    grid = commands.add_parser("covers", help="list books in the homepage cover grid")
    book = commands.add_parser("book", help="check the price and both store labels")
    book.add_argument("product", help="product handle or Unity Books NZ product URL")
    for command in (grid, book):
        command.add_argument("--json", action="store_true")
    url = BASE + "/"

    def meta():
        return provenance(url, "Unity Books", licence="Unity Books Wellington Ltd. All rights reserved.")

    try:
        args = parser.parse_args(argv)
        if args.command == "book":
            handle = args.product.strip()
            if handle.startswith(PRODUCT):
                handle = handle.removeprefix(PRODUCT).partition("#")[0].removesuffix("/")
            elif not HANDLE.fullmatch(handle) and not re.search(r"\s", handle):
                handle = plain(handle, handle=True)
            if not HANDLE.fullmatch(handle):
                raise InputError("use a handle or canonical https://www.unitybooks.co.nz/products/ link")
            url = PRODUCT + handle
        skipped = []
        rows = read(url, skipped)
        scope = "Homepage cover grid only" if args.command == "covers" else "One book edition"
        info = dict(meta(), total=len(rows), scope=scope, paging_complete=True,
                    stock_updated_at=None, price_updated_at=None)
        if args.command == "covers":
            info.update(partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
        if not rows:
            info["partial"] = True
            info["note"] = "None listed in the homepage cover grid. Covers may be missing. Book availability unknown."
        return result_envelope(rows, info)
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if isinstance(exc, nzfetch.UnexpectedReply):
            code = 6
        return error_envelope(code, str(exc), meta(), retry_after=getattr(exc, "retry_after", None))
    except ValueError as exc:
        return error_envelope(6, f"Could not verify the Unity Books page ({exc})", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print(f"{info['scope']} ({info['total']})")
        if info.get("skipped_count"):
            print("Partial grid. Skipped", info["skipped_count"], info["skipped"])
        if not data["results"]:
            print(info["note"])
        for row in data["results"]:
            print(row["title"], row["url"])
            if "isbn" in row:
                if row["byline"]:
                    print("By", row["byline"])
                if row["publisher"] or row["pages"]:
                    print("Publisher", row["publisher"] or "unknown", "• Pages", row["pages"] or "unknown")
                print(f"ISBN {row['isbn']} • {row['format'] or 'Format unknown'} • Published {row['published'] or 'unknown'}")
                print(f"NZD {row['price_nzd']} • Auckland {row['auckland']} • Wellington {row['wellington']}")
                print("Price and stock update times unknown")
        print(f"{info['source_url']} retrieved {info['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
