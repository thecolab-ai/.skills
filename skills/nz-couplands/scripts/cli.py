#!/usr/bin/env python3
"""Read one Coupland's Bakeries NZ food range or its subcategories."""
import unicodedata
import argparse
import html
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "www.couplands.co.nz"
BASE = "https://" + HOST
ROOT = BASE + "/our-foods/"
OWNER = "Coupland’s Bakeries"
LICENCE = "© Coupland’s Bakeries. All rights reserved."
NOTE = ("Undated catalogue. Prices may be stale. Null means price not displayed. "
        "Store stock, current promotions and delivery availability unknown.")
PATH = r"[a-z0-9-]+(?:/[a-z0-9-]+)?"


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def fold_variants(words):
    words = " ".join(re.sub(r"\band\b", "&", words).replace("&", " & ").split())
    return re.sub(r"\b(\d+)\s*(?:pk|pack)\b", r"\1pk", words)


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch(url):
    data, _, final = nzfetch.fetch_bytes(url, timeout=12, max_bytes=800000, allowed_hosts=[HOST])
    if final.removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Unexpected category redirect")
    return data.decode("utf-8-sig")


def text(value):
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", value)).split())


def category(url, name, parent):
    if (not name or not url.startswith(parent)
            or not re.fullmatch(r"[a-z0-9-]+/", url[len(parent):])
            or not re.fullmatch(PATH, url[len(ROOT):-1])):
        raise ValueError("Unrecognised category link")
    return dict(kind="category", name=name, path=url[len(ROOT):-1], url=url)


def product(card, name):
    link, = re.findall(r'<h6 class="product-title">\s*<a href="([^"]+)"', card)
    if not name or not re.fullmatch(re.escape(BASE) + r"/product/[a-z0-9-]+/", link):
        raise ValueError("Invalid product link")
    delivery, = re.findall(r'<div class="delivery">(.*?)</div>', card, re.S)
    options = [text(p) for p in re.findall(r"<p>(.*?)</p>", delivery, re.S)]
    if not options or text(delivery) != "Purchasing options " + " ".join(options):
        raise ValueError("Missing or changed purchasing labels")
    visibility, amount = one_price(card)
    return dict(kind="product", name=name, url=link, purchasing_options=options,
                price_nzd=amount, price_basis=visibility)


def one_price(card):
    panel, = re.findall(r'<div class="(show|hide)-price">(.*?)</div>', card, re.S)
    visibility, body = panel
    if visibility == "hide":
        return "not displayed", None
    # Ignore hidden markup entirely. Only accept one explicit display price.
    if re.search(r"<(?:sup|del|strike|s|ins)\b|display:\s*none|\bhidden\b", body, re.I):
        raise ValueError("Ambiguous pricing")
    match = re.fullmatch(r"(From:\s*)?\$\s*(\d+\.\d{2})", text(body))
    if not match or match[2] == "0.00":
        raise ValueError("Unverified amount")
    return "from" if match[1] else "listed", match[2]


def bread_names(page):
    """Join the displayed range heading to the dropdown by exact tile URL."""
    names = {}
    for tile in page.split('<h5 class="pb-1 px-2">')[1:]:
        heading, close, body = tile.partition("</h5>")
        links = re.findall(r'<a href="([^"]+)" class="btn-block-orange">View range</a>', body)
        if close and len(links) == 1 and text(heading):
            names[links[0]] = text(heading)
    return names


def parse(page, url):
    page = re.sub(r"<!--.*?-->|<(script|style|template|noscript)\b.*?</\1>", "", page, flags=re.I | re.S)
    canonical, = re.findall(r'<link rel="canonical" href="([^"]+)"', page)
    if ("</html>" not in page or canonical.removesuffix("/") != url.removesuffix("/")
            or re.search(r'woocommerce-pagination|rel=["\']next|/page/\d+/', page, re.I)):
        raise ValueError("Incomplete, wrong or paged range")
    if url == ROOT + "bread/":
        # The bread filter includes an extra range absent from the image tiles.
        names = bread_names(page)
        menu, = re.findall(r'<ul class="dd-menu">(.*?)</ul>', page, re.S)
        cards = re.findall(r"<li>(.*?)</li>", menu, re.S)
        if len(cards) != menu.count("<li"):
            raise ValueError("Incomplete bread ranges")
    else:
        body, = re.findall(r'<section class="products-wrapper">(.*?)</section>', page, re.S)
        cards = re.split(r'<div class="col-lg-4\b', body)[1:]
        if len(cards) < body.count('class="product-title"') + body.count("Visit product category "):
            raise ValueError("Changed card structure")
    rows, skipped, seen = [], [], set()
    for pos, card in enumerate(cards, 1):
        name = None
        try:
            if url == ROOT + "bread/":
                (link, label), = re.findall(r'<a href="([^"]+)">(.*?)</a>', card, re.S)
                name = text(label)
                row = category(link, name, url)
                if link in names:
                    row["range_name"] = names[link]
            elif "product-category" in card:
                title, = re.findall(r"<h5>(.*?)</h5>", card, re.S)
                name = text(title)
                link, = re.findall(r'<a\b[^>]*href="([^"]+)"', card)
                row = category(link, name, url)
            else:
                title, = re.findall(r'<h6 class="product-title">(.*?)</h6>', card, re.S)
                name = text(title)
                row = product(card, name)
            if row["url"] in seen:
                raise ValueError("Repeated entry")
            seen.add(row["url"])
            rows.append(row)
        except ValueError:
            skipped.append(dict(position=pos, name=name or None))
    if not rows:
        raise ValueError("No verifiable entries")
    return rows, skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("path", nargs="?", help="Range path from a listing, e.g. bread/daily-fresh")
    parser.add_argument("--search", help="Name or bread range fragment on this page, e.g. Daily Fresh or 4 pack")
    parser.add_argument("--json", action="store_true")
    url = ROOT
    try:
        args = parser.parse_args(argv)
        if args.path is not None:
            if not re.fullmatch(PATH, args.path):
                raise Invalid("Use the range path from a category listing")
            url += args.path + "/"
        term = plain(args.search)
        if args.search is not None and not term:
            raise Invalid("Empty search")
        rows, skipped = parse(fetch(url), url)
        # Keep literal fragments too, with the same pack boundary in both forms.
        folded = fold_variants(term)
        boundary = r"(?<!\d)" if re.match(r"\d+pk\b", folded) else ""
        literal = re.compile(boundary + re.escape(term))
        variant = re.compile(boundary + re.escape(folded))

        def matches(value):
            words = plain(value)
            return literal.search(words) or variant.search(fold_variants(words))

        results = [r for r in rows if matches(r["name"]) or matches(r.get("range_name"))]
        if not results:
            if skipped:
                raise ValueError(f"No verified match on incomplete page. Skipped {skipped}")
            raise Invalid("No matching names on this page")
        meta = provenance(url, OWNER, licence=LICENCE)
        meta.update(currency="NZD", note=NOTE, source_date=None, page_total=len(rows) + len(skipped),
                    returned=len(results), search=args.search, paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
        return result_envelope(results, meta)
    except Invalid as exc:
        code, message, retry = 2, str(exc), None
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        message, retry = str(exc), exc.retry_after
        if exc.status == 404 and not exc.limited and url != ROOT:
            code, message = 2, "Range not found. Check the current category paths."
    except ValueError as exc:
        code, message, retry = 6, f"Could not verify food range: {exc}", None
    return error_envelope(code, message, provenance(url, OWNER, licence=LICENCE), retry_after=retry)


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(doc["error"]["message"], m["source_url"], file=sys.stderr)
    else:
        print(OWNER, m["source_url"], "retrieved", m["retrieved_at"])
        print(m["note"])
        print(m["returned"], "shown of", m["page_total"], "on this page")
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], m["skipped"])
        for row in doc["results"]:
            if row["kind"] == "category":
                name = f"{row['range_name']} ({row['name']})" if "range_name" in row else row["name"]
                print(row["path"], name, row["url"], sep=" | ")
            else:
                price = row["price_basis"]
                if row["price_nzd"]:
                    price += " NZD " + row["price_nzd"]
                print(row["name"], price, ", ".join(row["purchasing_options"]), row["url"], sep=" | ")
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
