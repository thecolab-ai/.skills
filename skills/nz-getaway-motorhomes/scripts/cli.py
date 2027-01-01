#!/usr/bin/env python3
"""Read Getaway Motorhome Sales' advertised used vehicles in New Zealand."""
import html
import unicodedata
import argparse
from collections import Counter
from html import unescape
import json
from pathlib import Path
from urllib.parse import urlsplit
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "www.getawaymotorhomesales.co.nz"
BASE = "https://" + HOST
URL = BASE + "/catalog"
OWNER = "Getaway Motorhome Sales"
SCHEMA = "https://schema.org/"
TITLE = "Used Motorhomes and Campervans for Sale"
NOTICE = ("Undated catalogue. Preserve coming-soon titles. Prices in NZD, on-road costs and availability "
          "unverified. Berths are sleeping places. Travel seats unknown. Years refer to manufacture.")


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


def require(ok, message):
    if not ok:
        raise ValueError(message)


def text(value):
    require(isinstance(value, str) and value.strip() and "\ufffd" not in value, "missing or damaged text")
    return " ".join(value.split())


def field(card, label):
    value, = re.findall(r'<p\b[^>]*>([^<]+)</p><span\b[^>]*>' + label + r'</span>', card)
    return text(unescape(value))


def vehicle(pos, card, entry):
    require(entry["@type"] == "ListItem" and entry["position"] == pos, "unexpected listing position")
    item = entry["item"]
    offer = item["offers"]
    url = entry["url"]
    require("Vehicle" in item["@type"] and offer["itemCondition"] == SCHEMA + "UsedCondition"
            and offer["url"] == url and re.fullmatch(re.escape(URL) + r"/[a-z0-9-]+", url),
            "unverified vehicle type or listing URL")
    require(not re.search(r'<(?:s|strike|del)\b|\shidden\b|line-through|display\s*:\s*none|'
                          r'visibility\s*:\s*hidden|\ufffd', unescape(card), re.I),
            "damaged, hidden or withdrawn card")
    content = card.split('MuiCardContent-root', 1)[1]
    (path, title), = re.findall(r'<a [^>]*href="([^"]+)"[^>]*>([^<]+)</a>', content)
    title = text(unescape(title))
    require(BASE + path == url and title == text(item["name"]), "conflicting listing link or title")
    make, model, location, stock = [field(content, name) for name in ("Make", "Model", "Current location", "Stock number")]
    require(make == item["brand"]["name"] and model == item["model"] and stock == item["sku"],
            "conflicting make, model or stock number")
    price = offer["price"]
    require(type(price) is int and price > 0 and offer["priceCurrency"] == "NZD", "unknown price or currency")
    amount = re.search(r'<p\b[^>]*>(.*?)</p>', content)
    # Only the current price is outside the optional previous-price span.
    prices = amount and re.fullmatch(
        r'(?:<span class="MuiBox-root [^"]+">\$([1-9]\d*|[1-9]\d{0,2}(?:,\d{3})+)\.00</span> )?'
        + re.escape(f"${price:,}.00"), amount[1])
    require(prices, "conflicting displayed price")
    previous = int(prices[1].replace(",", "")) if prices[1] else None
    year = item["releaseDate"]
    distance = item["mileageFromOdometer"]
    km = distance["value"]
    require(type(km) is int and km >= 0 and distance["unitCode"] == "KMT"
            and re.fullmatch(r"(?:19|20)[0-9]{2}", year), "unknown odometer or year")
    chips = re.findall(r'<span class="MuiChip-label [^"]+">([^<]+)</span>', content)
    require(len(chips) == 3 and chips[0] == year and chips[2] == f"{km} km", "conflicting year or odometer")
    sleepers = re.fullmatch(r"([1-9][0-9]?) berths?", chips[1])
    require(sleepers and re.findall(r'<div title="([^"]+)"', content) ==
            [f"Year of manufacture: {year}", f"Sleeps up to {sleepers[1]} people",
             f"Odometer reading: {km} kilometers"], "unverified berths or specification labels")
    berths = int(sleepers[1])
    named = re.findall(r"\b(\d+)[ -]berths?\b", title, re.I)
    require(all(int(n) == berths for n in named), "title contradicts sleeping capacity")
    return dict(position=pos, title=title, make=make, model=model, year=int(year), location=location,
                berths=berths, kilometres=km, price_nzd=price, listing_url=url,
                stock_number=stock, previous_price_nzd=previous)


def parse(page):
    page = " ".join(re.sub("<!--.*?-->", "", page, flags=re.S).split())
    require(page.endswith("</html>") and re.findall(r'<link rel="canonical" href="([^"]+)"', page) == [URL]
            and re.findall(r'<h1\b[^>]*>([^<]+)</h1>', page) == [TITLE]
            and not re.search(r"""MuiPagination|rel\s*=\s*['"]?next\b|[?&]page=|load more""", page, re.I),
            "changed, paged or truncated catalogue")
    raw, = re.findall(r'<script type="application/ld\+json">(.*?)</script>', page)
    listing, = [v for v in json.loads(raw) if isinstance(v, dict) and v.get("@type") == "ItemList"]
    items = listing["itemListElement"]
    cards = re.split(r'(?=<div class="[^"]*\bMuiCard-root\b)', page)[1:]
    require(listing["name"] == TITLE and isinstance(items, list) and len(items) == len(cards)
            and listing.get("numberOfItems", len(items)) == len(items), "unverified catalogue size")

    require(items, "unverified empty catalogue")

    def identity(entry):
        if isinstance(entry, dict) and isinstance(entry.get("item"), dict):
            return str(entry.get("url")).casefold(), str(entry["item"].get("sku")).casefold()
        return "", ""

    ids = [identity(entry) for entry in items]
    links = Counter(url for url, _ in ids)
    stocks = Counter(stock for _, stock in ids)
    rows, skipped = [], []
    for pos, (entry, card, (url, stock)) in enumerate(zip(items, cards, ids), 1):
        try:
            require(links[url] == stocks[stock] == 1, "duplicate stock number or URL")
            require(card.count("MuiCardContent-root") == card.count("MuiCardActions-root") == 1,
                    "incomplete card")
            rows.append(vehicle(pos, card.partition("MuiCardActions-root")[0], entry))
        except (ValueError, KeyError, TypeError, IndexError) as exc:
            reason = str(exc) if isinstance(exc, ValueError) else "missing or malformed vehicle fields"
            item = entry.get("item") if isinstance(entry, dict) else None
            name = item.get("name") if isinstance(item, dict) else None
            if not isinstance(name, str) or not name.strip():
                name = f"Listing {pos}"
            skipped.append(dict(position=pos, name=name, reason=reason,
                                listing_url=url if re.fullmatch(re.escape(URL) + r"/[a-z0-9-]+", url) else None))
    require(rows, "no verified vehicle listings")
    return rows, skipped


def fetch_text(url, **kwargs):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, **kwargs)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != HOST or actual.port not in (None, 443)
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or actual.query):
        raise ValueError("Redirect changed the requested URL or filters")
    return body.decode("utf-8")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--location", help="exact city from the listing")
    parser.add_argument("--berths", type=int, help="exact sleeping capacity")
    parser.add_argument("--query", help="part of title, make and model, or exact stock number")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if any(s is not None and not plain(s) for s in (args.query, args.location)):
            raise Invalid("Enter nonblank filters")
        if args.berths is not None and not 1 <= args.berths <= 99:
            raise Invalid("Use a positive number of berths from 1 to 99")
        rows, skipped = parse(fetch_text(URL, allowed_hosts={HOST}, timeout=30, max_bytes=3000000))
        cities = sorted({r["location"] for r in rows})
        location = plain(args.location)
        if location and location not in {plain(city) for city in cities} and not skipped:
            raise Invalid("Choose a listed location from " + ", ".join(cities))
        query = plain(args.query)
        selected = [r for r in rows if (not location or location == plain(r["location"]))
                    and (not args.berths or args.berths == r["berths"])
                    and (query in plain(r["title"]) or query in plain(r["make"] + " " + r["model"])
                         or query == plain(r["stock_number"]))]
        meta = provenance(URL, OWNER, licence="© Travvia. All rights reserved.")
        meta.update(total=len(rows) + len(skipped), returned=len(selected), paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped, notice=NOTICE)
        if not selected:
            if skipped:
                return error_envelope(6, "No verified match in partial catalogue", meta)
            return error_envelope(2, "No matching vehicles", meta)
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if isinstance(exc, nzfetch.UnexpectedReply):
            code = 6
        return error_envelope(code, str(exc), provenance(URL, OWNER), retry_after=exc.retry_after)
    except (ValueError, TypeError, KeyError) as exc:
        return error_envelope(6, f"Cannot verify Getaway catalogue: {exc}", provenance(URL, OWNER))


if __name__ == "__main__":
    result = lookup(sys.argv[1:])
    print(json.dumps(result, ensure_ascii=False))
    sys.exit(result.get("error", {}).get("code", 0))
