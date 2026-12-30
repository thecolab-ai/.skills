#!/usr/bin/env python3
"""Browse a TANK NZ menu section or read one listed item's prices."""
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "www.tankjuice.co.nz"
BASE = "https://" + HOST
SECTIONS = {"smoothie": "/menu", "juice": "/category/juice", "wrap": "/category/wrap", "salad": "/category/salad"}
OWNER = "TANK New Zealand"
LICENCE = "All rights reserved. https://www.tankjuice.co.nz/terms-of-use"
NOTE = ("Page publication time only. Menu prices in NZD may be outdated. "
        "Store prices, surcharges, availability and checkout totals unknown.")


class Invalid(ValueError):
    pass


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch(url):
    data, _, final = nzfetch.fetch_bytes(url, timeout=12, max_bytes=600000, allowed_hosts=[HOST])
    if final.partition("#")[0].removesuffix("/") != url:
        raise ValueError("Unexpected redirect")
    return data.decode("utf-8-sig")


def publication(page):
    match = re.search(r"<!-- Last Published: (\w+ \w+ \d+ \d+ [\d:]+ GMT[+-]\d{4})", page)
    if not match or "</html>" not in page:
        raise ValueError("Missing publication time or incomplete page")
    stamp = datetime.strptime(match[1], "%a %b %d %Y %H:%M:%S GMT%z")
    if stamp > datetime.now(timezone.utc) + timedelta(minutes=5):
        raise ValueError("Future page publication")
    return stamp


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def menu(page, section):
    page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.S | re.I)
    title = "Menu" if section == "smoothie" else section.title()
    if (f"<title>{title} - Tank Juice" not in page or re.search(r"w-pagination|[?&]\w*page=", page, re.I)
            or re.search(r"""\brel\s*=\s*(?:["'](?:[^"']*\s)?next[\s"']|next[\s>])""", page, re.I)):
        raise ValueError("Wrong menu section or unexpected pagination")
    # Keep a damaged shop card separate even when its list role disappears.
    items = re.split(r'<div\b(?=[^>]*(?:role="listitem"|class="(?:[^"]*\s)?shop-item[\s"]))', page)[1:]
    cards = [item for item in items if "shop-item" in item.split(">", 1)[0]
             or 'href="/product/' in item or 'class="product-name"' in item]
    if not cards:
        raise ValueError("Missing menu cards")
    entries, skipped, quick_views = {}, [], {}
    links_by_card = [re.findall(r'<a\b[^>]*href="/product/([^"]*)"', card) for card in cards]
    counts = Counter(slug for links in links_by_card for slug in links)
    for pos, (card, links) in enumerate(zip(cards, links_by_card), 1):
        names = re.findall(r'<h4\b[^>]*class="product-name"[^>]*>(.*?)</h4>', card, re.S)
        name = clean(names[0]) if len(names) == 1 else ""
        opening = card.split(">", 1)[0]
        if ("shop-item" not in opening or 'role="listitem"' not in opening or len(links) != 1
                or not re.fullmatch("[a-z0-9-]+", links[0]) or not name or counts[links[0]] != 1):
            skipped.append(dict(position=pos, name=name or None, slug=links[0] if len(links) == 1 else None))
            continue
        slug = links[0]
        entries[slug] = dict(name=name, slug=slug, url=BASE + "/product/" + slug)
        # Compare single-size food cards only. Never return the quick-view amount.
        if section in ("wrap", "salad"):
            panels = re.findall(r'class="quick-view-description">(.*?)<h3>(.*?)</h3>', card, re.S)
            if len(panels) == 1 and plain(clean(panels[0][1])) == plain(name):
                match = re.fullmatch(r"\$\s*(\d+\.\d{2})\s*NZD", clean(panels[0][0]))
                if match:
                    quick_views[slug] = match[1]
    if not entries or any(page.count(marker) != sum(card.count(marker) for card in cards)
                          for marker in ('href="/product/', 'class="product-name"')):
        raise ValueError("Could not verify menu card boundaries")
    return entries, skipped, quick_views


def product_detail(page, name, section):
    # The desktop and mobile layouts repeat the same menu. Ignore unrelated
    # quick-view prices on recommendations below the product description.
    blocks = page.split('class="product-description">')[1:]
    expected = [section.title()] if section in ("wrap", "salad") else ["Mini", "Half", "Full"]
    result = []
    descriptions = set()
    for block in blocks:
        heading = re.search(r"<h1\b[^>]*>(.*?)</h1>", block, re.S)
        if not heading or plain(clean(heading[1])) != plain(name):
            raise ValueError("Detail heading differs from menu")
        description = re.match(r'\s*<p class="paragraph">(.*?)</p>', block[heading.end():], re.S)
        if description and clean(description[1]):
            descriptions.add(clean(description[1]))
        text = clean(block[:heading.start()])
        parts = re.findall(r"([A-Za-z]+)\s*\$\s*(\d+\.\d{2})", text)
        if ([label for label, amount in parts] != expected
                or re.sub(r"\s", "", text) != "".join(label + "$" + value for label, value in parts)):
            raise ValueError("Missing or unexpected price labels")
        rows = [dict(label=label, price_nzd=value) for label, value in parts]
        if result and result != rows:
            raise ValueError("Conflicting product prices")
        result = rows
    if not result:
        raise ValueError("No detail price panel")
    return result, descriptions


def prices(page, name, section):
    return product_detail(page, name, section)[0]


def resolve_product(query, entries, skipped):
    if query in entries:
        return entries[query]
    key = plain(query)
    matches = [row for row in entries.values() if key in (plain(row["name"]), plain(row["slug"]))]
    if len(matches) > 1:
        raise Invalid("Ambiguous product name. Supply an exact listing slug.")
    if skipped and (not matches or any(key in (plain(r["name"]), plain(r["slug"])) for r in skipped)):
        raise ValueError(f"Product unconfirmed in incomplete listing. Skipped {len(skipped)}: {skipped}")
    if not matches:
        raise Invalid("No matching product in this section")
    return matches[0]


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("section", choices=SECTIONS)
    parser.add_argument("--product", help="Printed product name or slug from this section")
    parser.add_argument("--json", action="store_true")
    url = BASE + "/menu"
    try:
        args = parser.parse_args(argv)
        if args.product is not None and (not plain(args.product) or re.search(r"[/\\]", args.product)):
            raise Invalid("Supply a product name or slug from a section listing")
        url = listing = BASE + SECTIONS[args.section]
        page = fetch(url)
        stamp = listed = publication(page)
        entries, skipped, quick_views = menu(page, args.section)
        note = NOTE
        rows = list(entries.values())
        if args.product:
            row = resolve_product(args.product, entries, skipped)
            slug = row["slug"]
            url = row["url"]
            page = fetch(url)
            stamp = publication(page)
            row["prices"], descriptions = product_detail(page, row["name"], args.section)
            row["description"] = next(iter(descriptions)) if len(descriptions) == 1 else None
            if len(descriptions) > 1:
                note += " Conflicting menu descriptions omitted."
            if args.section in ("wrap", "salad"):
                if slug not in quick_views:
                    note += " The listing quick-view data could not be compared with the product page."
                elif quick_views[slug] != row["prices"][0]["price_nzd"]:
                    note += " The listing quick-view data disagrees with the product page. Actual price unknown."
            rows = [row]
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=stamp.isoformat())
        meta.update(section=args.section, listing_url=listing, listing_published=listed.isoformat(),
                    section_total=len(entries) + len(skipped), returned=len(rows), partial=bool(skipped),
                    skipped_count=len(skipped), skipped=skipped, paging_complete=True, note=note,
                    possibly_stale=min(stamp, listed) < datetime.now(timezone.utc) - timedelta(days=90))
        return result_envelope(rows, meta)
    except Invalid as exc:
        code, message, retry = 2, str(exc), None
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        message, retry = str(exc), exc.retry_after
    except ValueError as exc:
        code, message, retry = 6, f"Could not verify TANK menu: {exc}", None
    return error_envelope(code, message, provenance(url, OWNER, licence=LICENCE), retry_after=retry)


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(doc["error"]["message"], m["source_url"], file=sys.stderr)
    else:
        print(OWNER, m["source_url"], "published", m["latest_data"], "retrieved", m["retrieved_at"])
        print(m["note"])
        if m["possibly_stale"]:
            print("Possibly stale. Page over 90 days old.")
        print(m["returned"], "shown of", m["section_total"], m["section"], "items")
        if m["partial"]:
            print("Partial listing. Skipped", m["skipped_count"], m["skipped"])
        for row in doc["results"]:
            print(row["slug"], row["name"], row["url"], sep=" | ")
            if row.get("description"):
                print(" ", row["description"])
            for price in row.get("prices", []):
                print(" ", price["label"], "NZD", price["price_nzd"])
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
