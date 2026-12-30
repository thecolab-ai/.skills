#!/usr/bin/env python3
"""Read the main tyre price grid for a size on Hyper Drive NZ."""
import unicodedata
import argparse
from collections import Counter
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qs, urlencode, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import provenance, result_envelope, error_envelope

HOST = "www.hyperdrive.co.nz"
BASE = "https://" + HOST
CATEGORY = BASE + "/products/category/227/tyres"
NOTE = ("NZD including GST unless stated otherwise. Listing price only. Check pack size and options. "
        "Fitting, Tyrewise and delivery may cost extra. No stock, fit or update time confirmed.")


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


def same_request(url, final):
    expected, actual = urlsplit(url), urlsplit(final)
    return (actual.scheme == expected.scheme and actual.netloc == expected.netloc
            and actual.path.removesuffix("/") == expected.path.removesuffix("/")
            and parse_qs(actual.query, keep_blank_values=True) == parse_qs(expected.query, keep_blank_values=True))


def fetch_text(url, **options):
    raw, _, final = nzfetch.fetch_bytes(url, expect_json=False, **options)
    if not same_request(url, final):
        raise ValueError("Unexpected destination for requested page")
    return raw.decode("utf-8")


def one(pattern, text):
    hit, = re.findall(pattern, text, re.S)
    return hit.strip()


def clean(text):
    value = " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())
    if not value or "\ufffd" in value:
        raise ValueError
    return value


HIDDEN = re.compile(r'<(?:s|strike|del|template|script|style)\b|<[^>]*(?:\bhidden\b|display\s*:\s*none|line-through)', re.I)


class Grid(HTMLParser):
    """Keep the visibility of enclosing divs and omit HTML comments."""

    def __init__(self):
        super().__init__()
        self.visibility = []
        self.cards = []
        self.wrappers = 0
        self.parts = None
        self.finished = False

    def handle_starttag(self, tag, attrs):
        if self.finished:
            return
        raw = self.get_starttag_text()
        classes = (dict(attrs).get("class") or "").split()
        if tag == "div":
            visible = not self.visibility or self.visibility[-1]
            self.visibility.append(visible and not HIDDEN.search(raw))
            if "product-inner-wrapper" in classes:
                self.wrappers += 1
        if tag == "a" and "product-content" in classes:
            self.parts = []
            self.cards.append((self.visibility[-1], dict(attrs).get("href") or "", self.parts))
        if self.parts is not None:
            self.parts.append(raw)

    def handle_data(self, data):
        if self.parts is not None:
            self.parts.append(html.escape(data))

    def handle_endtag(self, tag):
        if self.finished:
            return
        if self.parts is not None:
            self.parts.append(f"</{tag}>")
            if tag == "a":
                self.parts = None
        if tag == "div":
            self.visibility.pop()
            self.finished = not self.visibility


def rating_parts(text):
    """Read only recognisable labels. Keep dual load indices and the original text."""
    match = re.fullmatch(r"(\d{2,3}(?:\s*/\s*\d{2,3})?)?\s*([A-Z])?(?:\s*(?:XL|/BZ|\d+PLY))?",
                         text.strip(), re.I)
    if not match:
        return None, None
    load, speed = match.groups()
    return "".join(load.split()) if load else None, speed.upper() if speed else None


def card(block, size, path):
    if HIDDEN.search(block):
        raise ValueError
    brand_block = one(r'<div class="brand-image">(.*?)</div>', block)
    brand = clean(one(r'<img [^>]*alt="([^"]+)"', brand_block))
    name = one(r'<div class="name">(.*?)</div>', block)
    if re.search(r'<(?!/?span\b)', name, re.I):
        raise ValueError
    rating = clean(one(r'<span class="tyreloadspeedinfo">(.*?)</span>', name))
    if rating != size and not rating.startswith(size + " "):
        raise ValueError
    model = clean(name.split('<span class="tyreloadspeedinfo">')[0])
    price = one(r'<div class="price-area tyrePrice [^"]*">(.*?)</div>', block)
    if re.search(r'<(?!/?span\b)', price, re.I):
        raise ValueError
    label = re.fullmatch(r"(Now|From) \$((?:[1-9]\d{0,2}(?:,\d{3})*|[1-9]\d*)\.\d{2})", clean(price))
    if not label:
        raise ValueError
    load, speed = rating_parts(rating[len(size):])
    return dict(brand=brand, model=model, size_and_rating=rating, rating_unknown=not (load and speed),
                load_index=load, speed_symbol=speed,
                price_label=label[1],
                listing_price_nzd=label[2].replace(",", ""), url=BASE + path)


def parse(page, size):
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b[^>]*>.*?</\1>", "", page, flags=re.I | re.S)
    if ("</html>" not in page or "All prices are in NZD and include GST unless stated otherwise" not in page
            or not one("<title>(.*?)</title>", page).startswith(size + " Tyres |")):
        raise ValueError("Incomplete listing or unexpected size or currency")
    if 'id="ProductGrid"' not in page:
        article, = re.findall(r'<article class="tyre-search-products">(.*?)</article>', page, re.S)
        _, listing = article.split('class="pagination-form mobile-collapse2-body">')
        _, panel = listing.split("</form>")
        if re.search(r"""\brel\s*=\s*['"]?next\b|product-grid|unavailable|unable to load""", page, re.I):
            raise ValueError("Inconsistent empty listing")
        if not re.fullmatch(r'\s*</div>\s*</div>\s*<div class="well">\s*'
                            r"<h2>We currently don't have an item listed for your vehicle\. "
                            r"Please call us or check with your vehicle manufacturer</h2>"
                            r"\s*</div>\s*</div>\s*</div>\s*", html.unescape(panel)):
            raise ValueError("Missing or unreadable tyre listing")
        return [], dict(size=size, grid_count=0, total=None, paging_complete=False,
                        skipped_count=0, skipped=[], partial=True, updated_at=None,
                        coverage="Catalogue total unknown.", note="No tyres listed for this size. Stock unknown.")
    start, = re.finditer(r'<div\b[^>]*\bid="ProductGrid"[^>]*>', page)
    grid = Grid()
    grid.feed(page[start.start():])
    grid.close()
    if not grid.finished or grid.parts is not None:
        raise ValueError("Incomplete product grid")
    candidates, skipped = [], []
    for pos, (visible, path, parts) in enumerate(grid.cards, 1):
        label = f"card {pos}"
        try:
            if not re.fullmatch(r"/product/[0-9]+/[a-z0-9-]+\?associated=[0-9]+(?:%2C[0-9]+)*", path):
                raise ValueError
            label += " " + path
            if not visible:
                raise ValueError
            candidates.append((label, card("".join(parts), size, path)))
        except ValueError:
            skipped.append(label)
    links = Counter(r["url"] for _, r in candidates)
    rows = []
    for label, item in candidates:
        if links[item["url"]] != 1:
            skipped.append("duplicate " + label)
        else:
            rows.append(item)
    if not rows:
        raise ValueError("No verifiable tyre cards")
    for number in range(1, grid.wrappers - len(grid.cards) + 1):
        skipped.append(f"unrecognised card {number}")
    return rows, dict(size=size, grid_count=len(rows) + len(skipped), total=None, paging_complete=False,
                      skipped_count=len(skipped), skipped=skipped, partial=True, updated_at=None,
                      coverage="Main grid only. Catalogue total and further pages unknown.", note=NOTE)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("size", help="e.g. 205/55R16")
    parser.add_argument("--brand", help="part of the brand label")
    parser.add_argument("--json", action="store_true")
    url = CATEGORY

    def meta():
        return provenance(url, "Hyper Drive NZ", licence="© Hyper 2 Ltd. All rights reserved.")

    try:
        args = parser.parse_args(argv)
        match = re.fullmatch(r"([1-9][0-9]{2})\s*/\s*([1-9][0-9])\s*R\s*([1-9][0-9])",
                             args.size.strip().upper())
        if not match:
            raise Invalid("Use a size such as 205/55R16")
        size = f"{match[1]}/{match[2]}R{match[3]}"
        term = plain(args.brand) if args.brand is not None else ""
        if args.brand is not None and not term:
            raise Invalid("Enter a nonblank brand")
        url += "?" + urlencode(dict(tyreWidth=match[1], tyreProfile=match[2], tyreRim=match[3]))
        page = fetch_text(url, allowed_hosts=[HOST], timeout=20, max_bytes=3000000)
        rows, detail = parse(page, size)
        selected = [r for r in rows if term in plain(r["brand"])]
        if rows and not selected:
            if detail["skipped"]:
                return error_envelope(6, "Cannot verify brand coverage. Skipped: " + ", ".join(detail["skipped"]),
                                      dict(meta(), **detail, returned=0))
            raise Invalid("No matching brand on the returned grid")
        return result_envelope(selected, dict(meta(), **detail, returned=len(selected)))
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), meta(), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Could not verify Hyper Drive tyre listing ({exc})", meta())


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(m["returned"], "of", m["grid_count"], "cards. Partial.", m["coverage"])
        print(m["note"])
        if m["skipped"]:
            print("Skipped", m["skipped_count"], *m["skipped"])
        for r in data["results"]:
            rating = r["size_and_rating"]
            if r["rating_unknown"]:
                missing = "rating" if rating == m["size"] else "full rating"
                rating += f" ({missing} unknown)"
            print(r["brand"], r["model"], rating,
                  r["price_label"] + " $" + r["listing_price_nzd"], r["url"], sep=" • ")
        print(m["source_url"], "retrieved", m["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
