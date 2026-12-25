#!/usr/bin/env python3
"""Find PSW schools or check the uniform prices on one school catalogue page."""
import argparse
import html
import unicodedata
from decimal import Decimal
from html import unescape
import json
from pathlib import Path
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch

HOST = "psw.com.au"
ROOT = "https://" + HOST
STRAY = ("</div> not opened in <main#MainContent>",)  # in the shop's own template, after the list
INDEX = ROOT + "/collections"
MIN_SCHOOLS = 340
PAGE_SIZE = 24
NOTE = ("PSW listings only. Update date unknown. Use school-specific links. "
        "Price can depend on size. Stock, preorder status and uniform requirements unknown.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def fetch(url):
    html = nzfetch.fetch_text(url, allowed_hosts=[HOST], timeout=20, max_bytes=5_000_000, same_page=True)
    if "</html>" not in html or "\ufffd" in html:
        raise ValueError("Incomplete PSW page")
    return html


def clean(text):
    value = " ".join(unescape(text).split())
    if not value:
        raise ValueError("Missing label")
    return value


def directory(html):
    cards = re.findall(r'<a href="/collections/([a-z0-9-]+)">\s*(?:<img [^>]+>\s*)?'
                       r'<div class="az-card-body">\s*<p>([^<]+)</p>\s*</div>\s*</a>', html)
    handles = re.findall(r'data-collection-handle="([^"]+)"', html)
    if (len(cards) < MIN_SCHOOLS or len(cards) != html.count('<article class="az-card"')
            or handles != [h for h, _ in cards] or len(cards) != html.count('class="az-card-body"')):
        raise ValueError("Incomplete school directory")
    empty_page.whole_list(html)
    rows = {h: dict(handle=h, school=clean(name), url=INDEX + "/" + h) for h, name in cards}
    if len(rows) != len(cards):
        raise ValueError("Duplicate school handle")
    return rows


def item(card, handle, number):
    page, = re.findall(r'data-page="([0-9]+)"', card)
    title, = re.findall(r'<h3 class="h4">([^<]+)</h3>', card)
    target, = set(re.findall(r'href="\s*(/collections/[^"]+/products/[^"]+)"', card))
    if int(page) != number or not re.fullmatch(rf"/collections/{handle}/products/[a-z0-9-]+\?variant=[0-9]+", target):
        raise ValueError("Wrong page, school or variant link")
    prices = re.findall(r'<span class="price-item price-item--([a-z]+) ProductPrice">\$([0-9]+\.[0-9]{2})</span>', card)
    if len(prices) != card.count('class="price-item ') or [k for k, v in prices] not in (["regular"], ["min", "max"]):
        raise ValueError("Changed school price format")
    low, high = prices[0][1], prices[-1][1]
    if not 0 < Decimal(low) <= Decimal(high):
        raise ValueError("Invalid school price range")
    return dict(title=clean(title), min_aud=low, max_aud=high, url=ROOT + target)


def uniforms(html, school, url, number):
    canonical, = re.findall(r'rel="canonical"\s+href="([^"]+)"', html)
    name, = re.findall(r'<h1 class="school-name">([^<]+)</h1>', html)
    currency, = re.findall(r'Shopify.currency = (\{[^}]+\});', html)
    if canonical != url or clean(name) != school["school"] or empty_page.no_error(json.loads(currency))["active"] != "AUD":
        raise ValueError("Unexpected school, page or currency")
    count, = re.findall(r'class="TotalCountNumber">([0-9]+) items?</span>', html)
    total = int(count)
    pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
    if not 1 <= number <= pages <= 20:
        raise ValueError("Out of range or unexpectedly large catalogue")
    path = school["url"].removeprefix(ROOT)
    expected = [(rel, f"{path}?page={n}") for rel, n in (("prev", number - 1), ("next", number + 1)) if 1 <= n <= pages]
    links = re.findall(r'<link rel="(prev|next)" href="([^"]+)"', html)
    if sorted(links) != sorted(expected) or empty_page.next_page(html) != dict(expected).get("next"):
        raise ValueError("Unexpected page links")
    cards = re.findall(r'<li\s+id="[^"]+"\s+class="product-grid__item (.*?)</li>', html, re.S)
    if len(cards) != min(PAGE_SIZE, total - PAGE_SIZE * (number - 1)) or len(cards) != html.count('ref="cards[]"'):
        raise ValueError("Incomplete product grid")
    if not total:
        empty_page.check(html, region="results-list", notice="No products found.", damage=STRAY,
                         aside=("Skip to results list", "Shop By", "Sort By Most relevant", "View", "Shopping Options", "Filter"))
    rows = [item(card, school["handle"], number) for card in cards]
    if len({r["url"].split("?")[0] for r in rows}) != len(rows):
        raise ValueError("Duplicate product")
    return rows, total, pages


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("command", choices=["find", "uniforms"])
    parser.add_argument("school", help="part of a name for find, exact handle for uniforms")
    parser.add_argument("--page", type=int)
    parser.add_argument("--json", action="store_true")
    url = INDEX

    def meta():
        return provenance(url, "PSW", licence="Copyright PSW. No open licence identified.")

    try:
        args = parser.parse_args(argv)
        term = args.school.strip().casefold()
        if not any(c.isalnum() for c in term):
            raise Invalid("Enter a school name or handle")
        if args.page is not None and (args.command != "uniforms" or not 1 <= args.page <= 20):
            raise Invalid("Use --page 1 to 20 with uniforms only")
        index = directory(fetch(INDEX))
        info = meta()
        if args.command == "find":
            rows = [r for h, r in index.items() if plain(term) in plain(r["school"]) or term in h]
            if not rows:
                raise Invalid("No matching school in the PSW directory")
            info.update(total=len(index), page=1, pages=1)
        else:
            if term not in index:
                raise Invalid("Use an exact handle returned by find")
            number = args.page or 1
            url = index[term]["url"] + (f"?page={number}" if number > 1 else "")
            rows, total, pages = uniforms(fetch(url), index[term], url, number)
            info = dict(meta(), school=index[term]["school"], directory=info, total=total, page=number, pages=pages)
        info.update(returned=len(rows), paging_complete=info["pages"] == 1, partial=info["pages"] > 1, note=NOTE)
        if not rows:
            info["note"] += " No products listed by PSW for this school. Availability unknown."
        return result_envelope(rows, info)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta(),
                              retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError) as exc:
        return error_envelope(6, f"Could not verify uniform listing: {exc}", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print(info.get("school", "PSW schools"), "| page {page}/{pages}, {returned} of {total}".format(**info))
        print(info["note"])
        for row in data["results"]:
            if "handle" in row:
                print(row["school"], row["handle"], row["url"], sep=" | ")
            else:
                price = row["min_aud"]
                if row["max_aud"] != price:
                    price += "–" + row["max_aud"]
                print(row["title"], "AUD " + price, row["url"], sep=" | ")
        if "directory" in info:
            print(info["directory"]["source_url"], "retrieved", info["directory"]["retrieved_at"])
        print(info["source_url"], "retrieved", info["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
