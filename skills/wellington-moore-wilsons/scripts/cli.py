#!/usr/bin/env python3
"""Read the Moore Wilson’s online collection directory and product cards."""
import unicodedata
import argparse
import html
import json
from pathlib import Path
import re
import sys
from datetime import datetime
from xml.etree import ElementTree as ET

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

OWNER = "Moore Wilson's"
BASE = "https://www.moorewilsons.co.nz"
INDEX = BASE + "/sitemap.xml"
HTTP = dict(allowed_hosts={"www.moorewilsons.co.nz"}, timeout=10, max_bytes=3000000)
NS = "{*}"  # XML namespace wildcard


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment.replace("<!-- -->", ""))).split())


def directory():
    root = ET.fromstring(nzfetch.fetch_text(INDEX, **HTTP, same_page=True))
    maps = [x.text for x in root.findall(f"{NS}sitemap/{NS}loc")
            if x.text and "/collections/" in x.text]
    if (root.tag.split("}")[-1] != "sitemapindex" or not 1 <= len(maps) <= 10 or
            any(not re.fullmatch(re.escape(BASE) + r"/sitemap/collections/\d+\.xml", u) for u in maps)):
        raise ValueError("Unexpected collection sitemap index")
    listings, skipped = {}, []
    for url in maps:
        tree = ET.fromstring(nzfetch.fetch_text(url, **HTTP, same_page=True))
        if tree.tag.split("}")[-1] != "urlset" or not tree.findall(NS + "url"):
            raise ValueError("Missing collection URLs")
        for i, entry in enumerate(tree.findall(NS + "url"), 1):
            link = entry.findtext(NS + "loc") or ""
            handle = link.rsplit("/", 1)[-1]
            if (not re.fullmatch(re.escape(BASE) + "/collections/[a-z0-9-]+", link)
                    or handle in listings):
                skipped.append(f"{url} entry {i}: invalid or duplicate collection")
                continue
            modified = entry.findtext(NS + "lastmod")
            if modified:
                try:
                    datetime.fromisoformat(modified.replace("Z", "+00:00"))
                except ValueError:
                    modified = None
            listings[handle] = dict(handle=handle, url=link, sitemap_url=url, lastmod=modified)
    if not listings:
        raise ValueError("No readable collection URLs")
    return listings, skipped, len(maps)


def parse_page(page, collection):
    title = re.search(r'<h1 class="_collectionTitle_[^"]*">(.*?)</h1>', page, re.S)
    if not title or not clean(title[1]) or "</main>" not in page[title.end():]:
        raise ValueError("Missing or incomplete collection page")
    body = page[title.end():].split("</main>", 1)[0]
    links = re.findall(r'<a\b[^>]*href="([^"]*)"[^>]*>\s*<span>Load more</span>', body)
    following = None
    if links or re.search("Load more|data-pagination-next|direction=next", body, re.I):
        if len(links) != 1:
            raise ValueError("Unreadable pagination")
        following = BASE + html.unescape(links[0])
        if not re.fullmatch(re.escape(collection) + r"\?direction=next&cursor=[A-Za-z0-9%._~-]+", following):
            raise ValueError("Unexpected collection continuation")
    else:
        empty_page.no_next_page(page)
    cards = re.split(r'<div class="_productItemContainer_[^"]*">', body)[1:]
    if not cards:
        if following or not re.search(r"Oldest</option></select>(?:</div>\s*)+$", body) or "/products/" in body:
            raise ValueError("Unrecognised collection layout")
        empty_page.check(page, region=re.split(r"(?=<main\b)", page[:title.start()])[-1] + page[title.start():title.end()] + body + "</main>")
    if len(cards) != body.count('_productCard_'):
        raise ValueError("Product card boundaries changed")
    products, skipped = [], []
    for i, card in enumerate(cards, 1):
        product = re.search(r'<h3\b[^>]*>\s*<a\b[^>]*href="(/products/[a-zA-Z0-9_-]+)"[^>]*>(.*?)</a>', card, re.S)
        prices = re.search(r'<div class="_productPrices_[^"]*">(.*?)<div class="_productActionsContainer_', card, re.S)
        price_text = clean(prices[1]) if prices else ""
        name = clean(product[2]) if product else ""
        if not name or not re.search(r"NZ\$[\d,]+\.\d\d\b", price_text):
            skipped.append(name or f"unreadable card {i}")
            continue
        labels = [clean(x) for x in re.findall(r'<span class="_productTag_[^>]*>(.*?)</span>', card, re.S)]
        products.append(dict(name=name, url=BASE + product[1], prices_nzd=price_text, labels=labels))
    return clean(title[1]), products, skipped, following


def prices(item, pages):
    url = item["url"]
    rows, skipped, visited, seen = [], [], [], set()
    name = None
    while url and len(visited) < pages:
        current, products, bad, following = parse_page(nzfetch.fetch_text(url, **HTTP, same_page=True), item["url"])
        if name and (name != current or not (products or bad)):
            raise ValueError("Collection changed or disappeared during pagination")
        name = current
        visited.append(url)
        skipped.extend(f"page {len(visited)}: {s}" for s in bad)
        for product in products:
            if product["url"] in seen:
                skipped.append(f"duplicate: {product['name']}")
                continue
            rows.append(dict(product, page=len(visited)))
            seen.add(product["url"])
        if following in visited:
            raise ValueError("Repeated continuation")
        url = following
    if not rows and skipped:
        raise ValueError("No readable products")
    meta = provenance(item["url"], OWNER)
    meta.update(collection=name, collection_lastmod=item["lastmod"], pages=len(visited),
                paging_complete=url is None, next_url=url, skipped=skipped, total_seen=len(rows) + len(skipped))
    if not rows:
        meta["note"] = "No products listed in this collection. Stock and prices are unknown."
    return rows, meta


def render(rows, meta):
    print(f"{OWNER} | {meta['source_url']} | retrieved {meta['retrieved_at']}")
    if "collection" in meta:
        print(f"{meta['collection']} | online NZD | collection lastmod {meta['collection_lastmod'] or 'unknown'}")
        for row in rows:
            print(row["name"], *row["labels"], row["prices_nzd"], row["url"], sep=" | ")
    else:
        for row in rows:
            print(row["handle"], row["lastmod"] or "unknown", row["url"], sep=" | ")
    print(f"{len(rows)} returned, {meta['total_seen']} seen across {meta['pages']} pages")
    if meta.get("note"):
        print(meta["note"])
    if meta["partial"]:
        print("Partial results", *meta["skipped"], sep="\n")
    if meta.get("next_url"):
        print("More products", meta["next_url"])


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    machine = "--json" in argv
    parser = Parser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    listing = commands.add_parser("collections", help="Find collection handles")
    listing.add_argument("query", nargs="?", default="")
    products = commands.add_parser("prices", help="Read displayed collection prices")
    products.add_argument("handle")
    products.add_argument("--pages", type=int, choices=range(1, 11), default=3)
    for child in (listing, products):
        child.add_argument("--json", action="store_true")
    url = INDEX
    try:
        args = parser.parse_args(argv)
        items, skipped, count = directory()
        if args.command == "collections":
            words = plain(args.query).split()
            rows = [v for k, v in items.items() if all(w in plain(k) for w in words)]
            meta = provenance(INDEX, OWNER)
            meta.update(pages=count, paging_complete=True, total_seen=len(items) + len(skipped), skipped=skipped)
            if not rows:
                if skipped:
                    raise ValueError(f"No match, but {len(skipped)} sitemap entries could not be read")
                raise InputError("No collection handle contains all of those words")
        else:
            if args.handle not in items:
                if skipped:
                    raise ValueError("Incomplete collection directory, cannot verify handle")
                raise InputError("Unknown handle. Choose one from collections.")
            url = items[args.handle]["url"]
            rows, meta = prices(items[args.handle], args.pages)
        meta.update(returned=len(rows), partial=bool(meta["skipped"]) or not meta["paging_complete"])
    except (ValueError, ET.ParseError, nzfetch.FetchError) as exc:
        if isinstance(exc, InputError):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError):
            code = 5
        else:
            code = 6
        message = ("network error: " if code in (4, 5) else "") + str(exc)
        err = error_envelope(code, message, provenance(url, OWNER), retry_after=getattr(exc, "retry_after", None))
        if machine:
            print(json.dumps(err, ensure_ascii=False))
        else:
            print(message, file=sys.stderr)
        return code
    if machine:
        print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
    else:
        render(rows, meta)
    return 0


if __name__ == "__main__":
    sys.exit(main())
