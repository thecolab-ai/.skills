#!/usr/bin/env python3
"""Find the listed copies of one secondhand book by ISBN-13."""
import argparse
from collections import Counter
from decimal import Decimal
from html import unescape
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qs, urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from source_markup import visible_html

HOST = "www.brotherhoodbooks.org.au"
ROOT = "https://" + HOST
SEARCH = ROOT + "/catalogsearch/result/"
OWNER = "Brotherhood Books"
NOTE = ("Listed copy rows only. Stock and prices are undated and can change. "
        "Year is the copy label. No reservation, shipping cost or availability guarantee.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def isbn13(value):
    digits = plain(value).replace(" ", "")
    if not re.fullmatch("97[89][0-9]{10}", digits) or sum(
        int(digit) * (1 if i % 2 == 0 else 3) for i, digit in enumerate(digits)
    ) % 10:
        raise Invalid("Use a valid ISBN-13")
    return digits


def fetch_page(url):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, allowed_hosts=[HOST], timeout=20, max_bytes=2_000_000)
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.netloc.lower() != requested.netloc.lower()
            or actual.path.rstrip("/") != requested.path.rstrip("/")
            or parse_qs(actual.query, keep_blank_values=True) != parse_qs(requested.query, keep_blank_values=True)):
        raise ValueError("Unexpected redirect. Requested path or parameters changed.")
    return body.decode("utf-8", "replace")


def fetch(url):
    html = fetch_page(url)
    if "</html>" not in html or "\ufffd" in html or re.search(r"""rel\s*=\s*['"]next['"]""", html, re.I) or 'class="pages"' in html:
        raise ValueError("Incomplete or paged listing")
    return html


def clean(text):
    value = " ".join(unescape(re.sub("<[^>]+>", " ", text)).split())
    if not value:
        raise ValueError("Missing book field")
    return value


def title(html):
    heading, = re.findall(r'<h1 class="page-title"[^>]*>(.*?)</h1>', html, re.S)
    return clean(heading)


def without_suggestions(panel, isbn):
    # A no-results notice may contain links to *other* ISBN searches.
    item = (r'<dd class="item">\s*<a\s+href="' + re.escape(SEARCH)
            + r'\?q=([0-9]{13})"\s*>\s*\1\s*</a>\s*</dd>\s*')
    block = (r'<dl class="block">\s*<dt class="title">Did you mean</dt>\s*'
             + r'(?:' + item + r')+</dl>')
    matches = list(re.finditer(block, panel))
    if (len(matches) == 1 and isbn not in matches[0][0]
            and panel[:matches[0].start()].rstrip().endswith("Your search returned no results.")):
        return panel[:matches[0].start()] + panel[matches[0].end():]
    return panel


def listing(html, isbn):
    html = visible_html(html)
    html = re.sub(r"<!--.*?-->|<(script|template|style)\b[^>]*>.*?</\1>", "", html, flags=re.I | re.S)
    if title(html) != f"Search results for: '{isbn}'":
        raise ValueError("Different search")
    links = re.findall(r'<a class="product-item-link" href="([^"]+)">', html)
    if not links and "Your search returned no results" in html:
        panel = html.split("</h1>", 1)[1].split("</main>", 1)
        panel[0] = without_suggestions(panel[0], isbn)
        if (len(panel) != 2 or not re.search(
                r'<div class="message notice">\s*<div>\s*Your search returned no results\.\s*</div>\s*</div>', panel[0])
                or clean(panel[0]) != "Your search returned no results."
                or re.search(r"""<[^>]*(?:\shidden\b|aria-hidden\s*=\s*['"]?true|display\s*:\s*none|visibility\s*:\s*hidden)""",
                             panel[0], re.I)
                or re.search(r"product-item|toolbar-amount|unavailable|unable to load|>\s*Next\s*<|<a [^>]+href=[^>]+-\d{13}", panel[0], re.I)):
            raise ValueError("Inconsistent search notice")
        return None, 0
    counts = re.findall(r'<p class="toolbar-amount"[^>]*>(.*?)</p>', html, re.S)
    expected = f"{len(links)} Item" + ("s" if len(links) != 1 else "")
    if (not links or len(counts) != 2 or any(clean(c) != expected for c in counts)
            or len(links) != html.count('class="product-item-link"') or len(set(links)) != len(links)):
        raise ValueError("Missing, duplicate or incomplete search results")
    if any(not re.fullmatch(re.escape(ROOT) + r"/[a-z0-9-]+", link) for link in links):
        raise ValueError("Unexpected product link")
    exact = [link for link in links if link.endswith("-" + isbn)]
    if not exact:
        raise Invalid("No exact ISBN link among the results. Availability unknown.")
    if len(exact) != 1 or not re.fullmatch(re.escape(ROOT) + r"/[a-z0-9-]+-" + isbn, exact[0]):
        raise ValueError("Ambiguous or unexpected ISBN link")
    return exact[0], len(links)


def copy_row(body):
    fields = re.findall(r'<div data-th="([^"]+)"[^>]*>\s*<strong class="product-item-name">([^<]+)</strong>', body)
    if [k for k, v in fields] != ["Condition", "Cover", "Year"]:
        raise ValueError("Changed copy fields")
    condition, cover, year = [clean(v) for k, v in fields]
    if not re.fullmatch("[0-9]{4}", year):
        raise ValueError("Unexpected copy year")
    amount, = re.findall(r'data-price-amount="([0-9]+(?:\.[0-9]+)?)"\s+data-price-type="finalPrice"', body)
    shown, = re.findall(r'<span class="price">\$([0-9]+\.[0-9]{2})</span>', body)
    if Decimal(amount) != Decimal(shown) or Decimal(shown) <= 0:
        raise ValueError("Inconsistent AUD amount")
    return dict(condition=condition, cover=cover, year=year, price_aud=shown)


def book(html, isbn, url):
    canonical, = re.findall(r'<link\s+rel="canonical" href="([^"]+)"', html)
    code, = re.findall(r'<td class="col data" data-th="ISBN">([^<]+)</td>', html)
    author, = re.findall(r'<td class="col data" data-th="Author">([^<]+)</td>', html)
    currency, = re.findall(r'property="product:price:currency"\s+content="([^"]+)"', html)
    if code.strip() != isbn or url != canonical or currency != "AUD":
        raise ValueError("Wrong book, canonical link or currency")
    stock, = re.findall(r'<div class="stock [^"]+" title="Availability">(.*?)</div>', html, re.S)
    if clean(stock) != "In stock":
        raise ValueError("No verified in-stock listing. Recheck the book page.")
    _, table = html.split('id="super-product-table"')
    blocks = table.split('<div class="row copy-row ')[1:]
    if (not blocks or html.count("copy-row") != len(blocks)
            or any(html.count(f'data-th="{field}"') > len(blocks) for field in ("Condition", "Cover", "Year", "Qty"))):
        raise ValueError("Missing or incomplete copy table")
    rows = []
    for block in blocks:
        marker = re.match(r'sku-([A-Za-z0-9-]+)">', block)
        rows.append((marker[1] if marker else None, block))
    frequencies = Counter(sku for sku, _ in rows)
    copies, skipped = [], []
    for pos, (sku, body) in enumerate(rows, 1):
        try:
            if not sku or body.count('<div data-th="Qty"') != 1:
                raise ValueError("Incomplete copy row")
            if frequencies[sku] > 1:
                raise ValueError("Duplicate copy identifier")
            copies.append(copy_row(body.split('<div data-th="Qty"', 1)[0]))
        except ValueError as exc:
            skipped.append(f"Copy {pos} ({sku or 'unknown ID'}): {exc}")
    if not copies:
        raise ValueError("No verifiable copies. " + ", ".join(skipped))
    years = re.findall(r'<td class="col data" data-th="Publication(?:&#x20;| )Year">\s*([0-9]{4})\s*</td>', html)
    return dict(title=title(html), author=clean(author), isbn13=isbn, listing_stock=clean(stock),
                publication_year=years[0] if len(years) == 1 else None, copies=copies, skipped=skipped)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("isbn", help="ISBN-13, with optional spaces or hyphens")
    parser.add_argument("--json", action="store_true")
    url = SEARCH

    def meta():
        return provenance(url, OWNER, licence="No open licence identified")

    try:
        isbn = isbn13(parser.parse_args(argv).isbn)
        url += "?q=" + isbn
        target, hits = listing(fetch(url), isbn)
        if not hits:
            info = dict(meta(), total=0, returned=0, paging_complete=True,
                        note="None listed for this ISBN. Availability unknown.")
            return result_envelope([], info)
        search = dict(meta(), total=hits)
        url = target
        row = book(fetch(url), isbn, url)
        skipped = row.pop("skipped")
        count = len(row["copies"])
        info = dict(meta(), search=search, total=count + len(skipped), returned=count,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    paging_complete=True, note=NOTE)
        return result_envelope([row], info)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta(),
                              retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError) as exc:
        return error_envelope(6, f"Could not verify Brotherhood Books listing: {exc}", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    elif not data["results"]:
        print("{note} {source_url} retrieved {retrieved_at}".format(**data["meta"]))
    else:
        info = data["meta"]
        row, = data["results"]
        print("{title} | {author} | ISBN {isbn13} | {listing_stock}".format(**row))
        print("Listed copies {total} | {note}".format(**info))
        if row["publication_year"]:
            print("Listing publication year", row["publication_year"])
        if info["partial"]:
            print("Skipped", info["skipped_count"], *info["skipped"])
        for copy in row["copies"]:
            print("{condition} | {cover} | {year} | AUD {price_aud}".format(**copy))
        for source in (info["search"], info):
            print("{source_url} retrieved {retrieved_at}".format(**source))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
