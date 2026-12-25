#!/usr/bin/env python3
"""Read one page of used machinery advertised by Norwood New Zealand."""
import argparse
import html
import unicodedata
from collections import Counter
from html import unescape
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlencode

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page
import nzfetch


HOST = "www.norwood.co.nz"
BASE = "https://" + HOST
URL = BASE + "/used-equipment/"
OWNER = "Norwood"
SIZE = 18
NOTICE = ("Undated listings. Availability and update time unknown. Prices as displayed in NZ dollars. "
          "Keep the GST label. Totals and page boundaries can change between requests.")


# Norwood's own search form is untidy: a stray </button> and a <search-page> closed out of order.
FORM_DAMAGE = ("</button> not opened in <div>", "<search-page> not closed before </div> in <div>",
               "</search-page> not opened in <main#main-content>")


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
    return " ".join(nzfetch.fetch_text(url, allowed_hosts={HOST}, max_bytes=2000000, timeout=15, same_page=True).split())


def options(page):
    if not page.endswith("</html>"):
        raise ValueError("incomplete page")
    select, = re.findall(r'<select name="Location"[^>]*>(.*?)</select>', page)
    locations = re.findall(r'<option value="([0-9]*)"([^>]*)>([^<]+)</option>', select)
    brands = re.findall(r'<input [^>]*name="Brands\[([0-9]+)\]"[^>]*value="\1"([^>]*)> '
                        r'<label for="Form_Form_Brands_\1">([^<]+)</label>', page)
    if not locations or not brands:
        raise ValueError("missing filter controls")
    return locations, brands


def resolve(value, choices, flag):
    if value is None:
        return ""
    found = [key for key, _, name in choices if key and plain(unescape(name).strip()) == plain(value)]
    if len(found) != 1:
        raise Invalid(f"Unknown or ambiguous {flag}. Use the exact name on {URL}")
    return found[0]


LINK = r'<a href="(/used-equipment/[A-Za-z0-9-]+/)">'


def listing(card, region, brand):
    if "\ufffd" in unescape(card):
        raise ValueError("damaged text")
    path, = re.findall(LINK, card)
    make, = re.findall(r'_item_brand">([^<]+)</div>', card)
    title, = re.findall(r'_item_info_title">([^<]+)</div>', card)
    make, title = unescape(make).strip(), unescape(title).strip()
    if not title or not make or (brand and plain(brand) != plain(make)):
        raise ValueError("missing title or unexpected brand")
    tail, = re.findall(r'_item_info_meta">(.*)', card)
    match = re.fullmatch(
        r' (?:<div>Location: ([^<]+)</div> )?<div class=""> <strong>(\$[0-9]{1,3}(?:,[0-9]{3})*(?:\.[0-9]{2})?)'
        r'</strong> <span>((?:excl|incl) GST)</span> </div> </div> </div> </a> ?', tail)
    if not match:
        raise ValueError("unverified location, price or GST")
    place, price, gst = match.groups()
    place = unescape(place).strip() if place else None
    if region and (not place or plain(place) != plain(region)):
        raise ValueError("cannot verify selected location")
    return dict(title=title, brand=make, location=place, price_display=price, gst=gst, listing_url=BASE + path)


def parse(page, number, region, brand, location_id, brand_id):
    locations, brands = options(page)
    if ([key for key, attrs, _ in locations if "selected" in attrs] != [location_id]
            or [key for key, attrs, _ in brands if "checked" in attrs] != ([brand_id] if brand_id else [])):
        raise ValueError("site did not confirm the requested filters")
    count, = re.findall(r'id="results-meta"> <span> (No|[0-9]+) results? found </span>', page)
    total = 0 if count == "No" else int(count)
    section, = re.findall(r'id="results">(.*?)</ul>', page)
    cards = re.findall(r'<li\b[^>]*>(.*?)</li>', section)
    pages = (total + SIZE - 1) // SIZE
    if number > max(1, pages):
        raise Invalid("No such page for these filters")
    current = re.findall(r'<span class="page-num plain">([0-9]+)</span>', page)
    more = number < pages
    if (len(cards) != min(SIZE, total - SIZE * (number - 1))
            or len(cards) != section.count("<li") or len(cards) != section.count("</li>")
            or current != ([str(number)] if pages > 1 else [])
            or page.count('class="next link"') != int(more) or 'id="pagination"' not in page):
        raise ValueError("unverified page, navigation or card count")
    if (empty_page.next_page(page) is not None) != more:
        raise ValueError("next page link disagrees with the result count")
    if not total:
        asked = {"Location": location_id} if location_id else {}
        if brand_id:
            asked[f"Brands[{brand_id}]"] = brand_id
        empty_page.check(page, region="#results-meta", notice="No results found", fields=asked, damage=FORM_DAMAGE)
    rows, skipped = [], []
    counts = Counter(BASE + path for card in cards for path in re.findall(LINK, card))
    for pos, card in enumerate(cards, 1):
        try:
            row = listing(card, region, brand)
            if counts[row["listing_url"]] > 1:
                skipped.append(dict(position=pos, title=row["title"], listing_url=row["listing_url"],
                                    reason="duplicate listing link"))
            else:
                rows.append(row)
        except ValueError as exc:
            titles = re.findall(r'_item_info_title">([^<]+)</div>', unescape(card))
            title = titles[0] if len(titles) == 1 and "\ufffd" not in titles[0] else None
            skipped.append(dict(position=pos, title=title, reason=str(exc)))
    return total, more, rows, skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--location", type=str.strip, help="exact region on Norwood's menu")
    parser.add_argument("--brand", type=str.strip, help="exact brand on Norwood's menu")
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        if not 1 <= args.page <= 10000 or "" in (args.location, args.brand):
            raise Invalid("Use page 1 to 10000 and nonblank filters")
        params = {}
        location_id = brand_id = ""
        if args.location or args.brand:
            locations, brands = options(fetch(URL))
            location_id = resolve(args.location, locations, "location")
            brand_id = resolve(args.brand, brands, "brand")
            if location_id:
                params["Location"] = location_id
            if brand_id:
                params[f"Brands[{brand_id}]"] = brand_id
        if args.page > 1:
            params["start"] = (args.page - 1) * SIZE
        if params:
            url += "?" + urlencode(params)
        total, more, rows, skipped = parse(fetch(url), args.page, args.location, args.brand, location_id, brand_id)
        meta = provenance(url, OWNER)
        meta.update(total=total, page=args.page, page_size=SIZE, next_page=args.page + 1 if more else None,
                    returned=len(rows), paging_complete=not more, partial=bool(skipped),
                    skipped_count=len(skipped), skipped=skipped, notice=NOTICE, currency="NZD")
        if not total:
            meta["note"] = "No equipment listed. Availability is unknown."
            return result_envelope([], meta)
        if not rows:
            return error_envelope(6, "No verifiable listings on page", meta)
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if isinstance(exc, nzfetch.UnexpectedReply):
            code = 6
        return error_envelope(code, str(exc), provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify Norwood page: {exc}", provenance(url, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    else:
        print(OWNER, m["source_url"], "retrieved", m["retrieved_at"])
        if m.get("partial"):
            print("Partial page. Skipped", m["skipped_count"], m["skipped"])
        if "error" in data:
            print(data["error"]["message"], file=sys.stderr)
        else:
            print("Page", m["page"], "| returned", m["returned"], "of", m["total"], "| next", m["next_page"])
            print(m.get("note", NOTICE))
            for row in data["results"]:
                print(row["title"], row["brand"], row["location"] or "unknown location",
                      row["price_display"], row["gst"], row["listing_url"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
