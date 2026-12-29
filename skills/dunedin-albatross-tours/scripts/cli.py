#!/usr/bin/env python3
"""Read public tour cards and visitor price tables at the Royal Albatross Centre."""
import argparse
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import urlsplit

from provenance import provenance, error_envelope, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "albatross.org.nz"
URL = f"https://{HOST}/tours/"
OWNER = "Royal Albatross Centre"
NOTE = ("NZD. Price date and availability unknown. A 'from' price can be an additional-person rate. "
        "Check visitor types and group sizes before quoting. Blank amounts are unknown.")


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


def visible(fragment):
    text = re.sub(r"<br\s*/?>", " ", fragment)
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", text)).split())


def fetch(url):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, max_bytes=1_000_000, timeout=16)
    target = urlsplit(final)
    if (target.scheme != "https" or target.hostname != HOST or target.query
            or target.path.rstrip("/") != urlsplit(url).path.rstrip("/")):
        raise ValueError("Unexpected tour page redirect")
    page = raw.decode("utf-8")
    page = re.sub(r"<!--.*?-->|<script\b[^>]*>.*?</script>", "", page, flags=re.I | re.S)
    if "</html>" not in page or re.search(
            r"""\brel\s*=\s*(?:['"][^'"<>]*\bnext\b|next\b)|class\s*=\s*['"][^'"]*(?:load-more|pagination)""", page, re.I):
        raise ValueError("Incomplete or paged listing")
    return page


def one(pattern, text):
    field, = re.findall(pattern, text, re.S)
    return visible(field)


def amount(value):
    if not re.fullmatch(r"[1-9]\d*(?:\.\d{2})?", value):
        raise ValueError("Unknown fare format")
    return value


def check_price_markup(fragment):
    if re.search(r"<(?:del|s|strike)\b|line-through", fragment, re.I):
        raise ValueError("Struck price")


def catalogue(page):
    marker = '<article class="activity-single__inner activity-single--card">'
    card = re.compile(marker + r"(.*?)</article>", re.S)
    blocks = card.findall(page)
    if len(blocks) != page.count(marker) or 'class="activity__price"' in card.sub("", page):
        raise ValueError("Incomplete tour cards")
    tours, skipped = [], []
    for i, block in enumerate(blocks, 1):
        title = None
        try:
            heading, = re.findall(r'<h4 class="activity__title[^"]*">(.*?)</h4>', block, re.S)
            title = visible(heading)
            check_price_markup(block)
            if block.count('class="activity__price"') != 1:
                raise ValueError
            path = one(r'href="(/(?:[a-z0-9-]+/)+)"', heading)
            duration = one(r'aria-label="Duration [^"]+">([^<]+)</span>', block)
            ages = one(r'aria-label="Ages [^"]+">([^<]+)</span>', block)
            price = one(r'<span class="currency-symbol">NZ\$</span>([^<]+)</span>', block)
            if (not title or not duration or not ages or '<span class="from">From</span>' not in block
                    or one(r'<span class="visually-hidden">(.*?)</span>', block) != title):
                raise ValueError
            summaries = re.findall(r'<div class="block prose activity__summary">(.*?)</div>', block, re.S)
            types = re.findall(r'aria-label="Item Type [^"]+">([^<]+)</span>', block)
            tours.append(dict(summary=visible(summaries[0]) if len(summaries) == 1 else None,
                              tour_types=[visible(item) for item in types], tour=title,
                              slug=path.split("/")[-2], url=f"https://{HOST}{path}",
                              duration=duration, ages=ages, from_nzd=amount(price)))
        except ValueError:
            skipped.append(f'card {i} {title or "(untitled)"}')
    if not tours and (blocks or "activity-single" in page or not re.search(
            r'<div class="grid -wrap activity-grid-wrap"\s*>\s*</div>', page)):
        raise ValueError("No verifiable tours")
    return tours, skipped


def table_rows(body):
    marker = '<div class="customer-type prices__list">'
    # The mobile and desktop tables repeat the same fares.
    pieces = body.split('<div class="customer-types-prices-table prices">')[1:]
    tables = []
    for piece in pieces:
        rows = re.findall(marker + r"(.*?)</div>", piece, re.S)
        outside = re.sub(marker + r".*?</div>", "", piece, flags=re.S)
        if ((not rows and not piece.lstrip().startswith("</div>")) or len(rows) != piece.count(marker)
                or 'class="price__amount"' in outside):
            raise ValueError("Incomplete visitor prices")
        tables.append(rows)
    if not tables or (any(tables) and not all(tables)):
        raise ValueError("Conflicting or missing visitor tables")
    # Copies can differ in order even with the same number of rows.
    indexed = []
    for table in tables:
        by_label = {}
        for pos, row in enumerate(table):
            headings = re.findall(r"<h3>(.*?)</h3>", row, re.S)
            label = plain(visible(headings[0])) if len(headings) == 1 else ""
            if label in by_label:
                raise ValueError("Ambiguous visitor tables")
            # Keep damaged rows for the omission count. Never pair them by name.
            by_label[label or pos] = row if label else ""
        indexed.append(by_label)
    # Count one damaged copy once when the other headings still align.
    if len({len(table) for table in indexed}) == 1 and all(
            len({key for key in keys if isinstance(key, str)}) <= 1 for keys in zip(*indexed)):
        return zip(*(table.values() for table in indexed))
    labels = dict.fromkeys(label for table in indexed for label in table)
    return [tuple(table.get(label, "") for table in indexed) for label in labels]


def fare(fragment):
    check_price_markup(fragment)
    label = one(r"<h3>(.*?)</h3>", fragment)
    note = one(r'<h4 class="customer-type-subtitle subtitle">(.*?)</h4>', fragment)
    currency = one(r'<span class="price__currency-symbol">(.*?)</span>', fragment)
    value = one(r'<span class="price__amount">([^<]*)</span>', fragment)
    if not label or not note or currency != ("NZ$" if value else ""):
        raise ValueError("Changed currency or missing visitor type")
    return dict(visitor=label, conditions=note, price_nzd=amount(value) if value else None)


def fares(page, tour):
    if (re.findall(r'<link rel="canonical" href="([^"]+)"', page) != [tour["url"]]
            or plain(one(r"<h1\b[^>]*>(.*?)</h1>", page)) != plain(tour["tour"])):
        raise ValueError("Mismatched tour page")
    paragraphs = map(visible, re.findall(r"<p\b[^>]*>(.*?)</p>", page, re.S))
    notes = list(dict.fromkeys(p for p in paragraphs if p.casefold().startswith("suitable for groups")))
    rows, skipped = [], []
    for i, copies in enumerate(table_rows(page), 1):
        try:
            first, *others = map(fare, copies)
            if any(row != first for row in others):
                raise ValueError("Conflicting fares")
            rows.append(dict(first, group_notes=notes))
        except ValueError:
            labels = re.findall(r"<h3>(.*?)</h3>", "".join(copies), re.S)
            skipped.append(f'fare {i} {visible(labels[0]) if labels else "(unknown)"}')
    if (rows or skipped) and not any(r["price_nzd"] for r in rows):
        raise ValueError("No verified fares")
    return rows, skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("slug", nargs="?", help="Tour slug or exact tour name from the listing")
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        term = plain(args.slug)
        if args.slug is not None and (not term or not re.fullmatch(r"[a-z0-9 ]+", term)):
            raise Invalid("Enter a tour slug or name from the list")
        tours, skipped = catalogue(fetch(URL))
        rows = tours
        extra = {}
        if term:
            if not tours:
                raise ValueError("Empty listing. Tour match unknown.")
            matches = [t for t in tours if term in (plain(t["slug"]), plain(t["tour"]))]
            if not matches and not skipped:
                raise Invalid("No matching tour. Omit the slug to list choices.")
            if len(matches) != 1:
                raise ValueError("No unique match. Unverified cards " + str(skipped))
            tour = matches[0]
            url = tour["url"]
            if skipped:
                extra.update(listing_skipped=skipped, listing_skipped_count=len(skipped))
            rows, skipped = fares(fetch(url), tour)
            extra.update(listing_url=URL, listing=tour,
                         from_price_matches=[r["visitor"] for r in rows if r["price_nzd"] == tour["from_nzd"]])
        meta = provenance(url, OWNER)
        meta.update(**extra, total=len(rows) + len(skipped), returned=len(rows), paging_complete=True,
                    partial=bool(skipped or extra.get("listing_skipped")), skipped=skipped,
                    skipped_count=len(skipped), price_date=None, note=NOTE)
        if not tours:
            meta.update(partial=True, note="No tours listed. Availability unknown. " + NOTE)
        elif not rows:
            meta.update(partial=True, note="No fares listed for this tour. Visitor prices unknown. " + NOTE)
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify tour prices. {exc}", provenance(url, OWNER))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], data["meta"]["source_url"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(OWNER, meta["source_url"], "retrieved", meta["retrieved_at"])
        print("{returned} of {total} rows | single page".format(**meta), meta["note"])
        if meta.get("listing_skipped"):
            print("Partial listing. Skipped", meta["listing_skipped_count"], *meta["listing_skipped"])
        if meta["skipped_count"]:
            print("Partial. Skipped", meta["skipped_count"], *meta["skipped"])
        if "listing" in meta and data["results"]:
            print("{tour} | {duration} | {ages}".format(**meta["listing"]))
            if meta["listing"]["summary"]:
                print(meta["listing"]["summary"])
            print(*data["results"][0]["group_notes"] or ["Group suitability unknown"], sep="\n")
            for row in data["results"]:
                price = "NZD " + row["price_nzd"] if row["price_nzd"] else "price unknown"
                print(row["visitor"], row["conditions"], price, sep=" | ")
        else:
            for row in data["results"]:
                print("{tour} | {duration} | {ages} | from NZD {from_nzd} | {slug} | {url}".format(**row))
                if row["tour_types"]:
                    print(", ".join(row["tour_types"]))
                if row["summary"]:
                    print(row["summary"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
