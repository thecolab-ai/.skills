#!/usr/bin/env python3
"""Look up a used campervan or motorhome advertised by Elite RV Australia."""
import html
import unicodedata
import argparse
from collections import Counter
from html import unescape
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from source_markup import visible_html

HOST = "www.auto-trail.com.au"
BASE = "https://" + HOST
URL = BASE + "/used-motorhomes/"
NOTICE = ("Personal lookup only. No bulk copying. Prices in AUD with individual charge terms. "
          "Undated stock list. Price and availability unconfirmed. Year is model year, distance is km.")
LICENCE = "© Elite RV and licensors. " + BASE + "/terms-of-use/"
# Showroom labels in the used-stock navigation, keyed by the actual dealer address.
SHOWROOMS = {"burleigh heads qld": "gold coast", "lynbrook vic": "melbourne"}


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


def clean(value):
    require(isinstance(value, str) and value.strip() and "\ufffd" not in value and "\x00" not in value,
            "missing or corrupt field")
    return " ".join(value.split())


def visible(card, pattern):
    value, = re.findall(pattern, card)
    return clean(unescape(value))


def vehicle(card, entry, dealers):
    require(not re.search(r'<(?:s|strike|del|script|template)\b|\bhidden\b|line-through|display\s*:\s*none|'
                          r'visibility\s*:\s*collapse\b|'
                          r'\ufffd|\b(?:sold|on hold|withdrawn|reserved|deposit taken)\b', unescape(card), re.I),
            "damaged, hidden or withdrawn listing")
    image, = re.findall(r'<div class="vcard-img">(.*?)<div class="vcard-b">', card, re.S)
    badges = re.findall(r'<span class="ptag">([^<]+)</span>', image)
    label = clean(unescape(badges[0])) if badges else None
    require(len(badges) <= 1 and " ".join(unescape(re.sub("<[^>]+>", " ", image)).split()) == (label or ""),
            "unrecognised image badge")
    attrs = card.split(">", 1)[0]
    require("vcard" in visible(attrs, r'\sclass="([^"]*)"').split(), "unexpected card class")
    text = unescape(re.sub(r"<[^>]+>", " ", card))
    if re.search(r"\bunder\s+offer\b", text, re.I) or re.search(r"\sdata-offer(?:\s|=|$)", attrs):
        require(label and "under offer" in label.casefold(), "unverified under-offer badge")
    path = visible(attrs, r' href="([^"]+)"')
    match = re.fullmatch(r"/[a-z0-9-]+-([0-9]+)/", path)
    require(match and card.count("href=") == 1, "unexpected listing link")
    item = entry["item"]
    offer = item["offers"]
    require(item["@type"] == "Vehicle" and entry["@type"] == "ListItem" and item["url"] == BASE + path
            and offer["@type"] == "Offer" and offer["itemCondition"] == "https://schema.org/UsedCondition"
            and "availability" not in offer, "changed vehicle status or URL")
    (title, subtitle), = re.findall(r'<h2 class="vcard-t">([^<]+)(?:<small>([^<]*)</small>)?</h2>', card)
    name = clean(unescape(title))
    subtitle = unescape(subtitle).strip()
    features = clean(subtitle) if subtitle else None
    year = visible(card, r'<div class="vcard-y">([0-9]{4})</div>')
    require(f"{year} {name}" == clean(item["name"]) and year == item["vehicleModelDate"],
            "inconsistent model or year")
    place = dealers[offer["seller"]["@id"]]
    location = clean(place["addressLocality"]) + ", " + clean(place["addressRegion"])
    price = offer["price"]
    require(type(price) is int and price > 0 and offer["priceCurrency"] == "AUD", "invalid price or currency")
    amount, = re.findall(r'<div class="vcard-price">([^<]+)<small>([^<]+)</small></div>', card)
    charge = clean(unescape(amount[1]))
    require(amount[0] == f"${price:,}" and charge in ("Exc. Gov. Charges", "Drive Away"),
            "conflicting price or unknown charge terms")
    distance = item["mileageFromOdometer"]
    km = distance["value"]
    require(type(km) is int and km >= 0 and distance["unitCode"] == "KMT"
            and visible(card, r"<div><b>Odometer</b>([^<]+)</div>") == f"{km:,} km", "conflicting odometer")
    drive = visible(card, r"<div><b>Drivetrain</b>([^<]+)</div>")
    kind = visible(card, r"<div><b>Type</b>([^<]+)</div>")
    require(kind == item["bodyType"], "conflicting type")
    for key, expected in (("year", year), ("price", str(price)), ("km", str(km)), ("loc", location),
                          ("make", clean(item["brand"]["name"])), ("body", kind)):
        require(visible(attrs, f' data-{key}="([^"]+)"') == expected, "conflicting " + key)
    return dict(listing_id=match[1], model=name, features=features, year=int(year), body_type=kind, location=location,
                price_aud=price, charge_terms=charge, badge=label, kilometres=km, drivetrain=drive, url=item["url"])


def parse(page):
    page = visible_html(page, keep_scripts=True, prices=True, retain_hidden=r'<a\b[^>]*\bclass="vcard"')
    page = re.sub(r"<!--.*?-->|<(template|noscript)\b.*?</\1>", "", page, flags=re.S | re.I)
    require(page.rstrip().endswith("</html>") and f'<link rel="canonical" href="{URL}">' in page
            and "<h1>Used motorhomes for sale in Australia</h1>" in page
            and not re.search(r'''rel=["']next|load more|next page''', page, re.I), "unexpected stock page or paging")
    raw, = re.findall(r'<script type="application/ld\+json"[^>]*>(.*?)</script>', page, re.S)
    graph = json.loads(raw)["@graph"]
    listing, = [e for e in graph if e["@type"] == "ItemList" and e["@id"] == URL + "#stock"]
    dealers = {e["@id"]: e["address"] for e in graph if e["@type"] == "AutoDealer"}
    entries = listing["itemListElement"]
    require(isinstance(entries, list) and type(listing["numberOfItems"]) is int and len(entries) == listing["numberOfItems"],
            "incomplete vehicle data")
    require(not re.search(r'<(?:div|section|main)\b[^>]*(?:\shidden(?:[ >]|=)|aria-hidden="true"|'
                          r'display\s*:\s*none|visibility\s*:\s*(?:collapse|hidden))'
                          r'[^>]*>\s*(?:<div class="shell">\s*)?<div class="vgrid"', page, re.I),
            "hidden stock section")
    grid, = re.findall(r'<div class="vgrid" id="vgrid">(.*?)</div>\s*<p class="fnone"', page, re.S)
    cards = re.findall(r'<a\b[^>]*>.*?</a>', grid, re.S)
    require(len(entries) == len(cards) == len(re.findall(r'<a\b', grid)), "card count differs from published total")
    if not entries:
        markup = re.sub(r"<(script|style)\b.*?</\1>", "", page, flags=re.I | re.S)
        stock_text = clean(unescape(re.sub(r"<[^>]*>", " ", markup)))
        require(not grid.strip()
                and not re.search(r"\b[1-9]\d* (?:vehicles?|used motorhomes?)\b", stock_text, re.I)
                and not re.search(r"""content=['"][1-9]\d* used motorhomes|class=['"][^'"]*\bvcard\b""", page, re.I),
                "unexpected content in empty stock grid")
        return [], []
    rows, skipped, parsed = [], [], []
    for pos, (card, entry) in enumerate(zip(cards, entries), 1):
        try:
            require(entry["position"] == pos, "unexpected listing order")
            parsed.append((pos, vehicle(card, entry, dealers)))
        except (ValueError, KeyError, TypeError) as exc:
            reason = str(exc) if isinstance(exc, ValueError) else "missing listing or dealer field"
            title = re.search(r'<h2 class="vcard-t">([^<]+)', card)
            link = re.search(r' href="/[a-z0-9-]+-([0-9]+)/"', card)
            skipped.append(dict(position=pos, reason=reason, model=unescape(title[1]).strip() if title else None,
                                listing_id=link[1] if link else None))
    # A damaged card can still identify a competing offer for the same ID.
    counts = Counter(row["listing_id"] for _, row in parsed)
    counts.update(row["listing_id"] for row in skipped if row["listing_id"])
    for pos, row in parsed:
        if counts[row["listing_id"]] > 1:
            skipped.append(dict(position=pos, reason="duplicate listing ID", model=row["model"],
                                listing_id=row["listing_id"]))
        else:
            rows.append(row)
    require(rows, "no verified vehicle cards")
    return rows, skipped


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, allowed_hosts={HOST}, timeout=25, max_bytes=3000000)
    actual = urlsplit(final)
    if (actual.scheme != "https" or actual.netloc.lower() != HOST or actual.query
            or actual.path.rstrip("/") != urlsplit(url).path.rstrip("/")):
        raise ValueError("Unexpected stock page URL or filters")
    return body.decode("utf-8", "replace")


def matches_location(place, location):
    suburb, state = map(plain, location.rsplit(", ", 1))
    full = f"{suburb} {state}"
    return place in (suburb, state, full, SHOWROOMS.get(full))


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--model", help="substring of model name")
    parser.add_argument("--location", help="dealer suburb, suburb with state, state code or showroom city")
    parser.add_argument("--body-type", type=plain, choices=["motorhome", "campervan"])
    parser.add_argument("--id", help="listing ID from the vehicle URL")
    parser.add_argument("--json", action="store_true", help="always JSON")
    summary = dict(notice=NOTICE)
    try:
        args = parser.parse_args(argv)
        if not any((args.model, args.location, args.id, args.body_type)):
            raise Invalid("Choose a model, location, body type or listing ID for a personal lookup")
        if args.id is not None and not re.fullmatch("[0-9]+", args.id):
            raise Invalid("Use a numeric listing ID")
        model = plain(args.model)
        place = plain((args.location or "").replace(",", " "))
        if (args.model is not None and not model) or (args.location is not None and not place):
            raise Invalid("Use nonblank filters")
        rows, skipped = parse(fetch(URL))
        matched = [r for r in rows if model in plain(r["model"])
                   and (not args.id or r["listing_id"] == args.id)
                   and (not args.body_type or plain(r["body_type"]) == args.body_type)
                   and (not place or matches_location(place, r["location"]))]
        results = matched[:5]
        summary.update(total=len(rows)+len(skipped), matched=len(matched), returned=len(results),
                       truncated=len(results) < len(matched), paging_complete=True,
                       partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
        if not rows:
            summary["notice"] = "No used vehicles listed. Availability unknown. " + NOTICE
        elif not results:
            if skipped:
                raise ValueError("no verified match in partial stock list")
            raise Invalid("No matching used listing")
        return result_envelope(results, dict(provenance(URL, "Elite RV", licence=LICENCE), **summary))
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(URL, "Elite RV"), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError) as exc:
        code, message = 6, f"Cannot verify Elite RV stock: {exc}"
    return error_envelope(code, message, dict(provenance(URL, "Elite RV"), **summary))


if __name__ == "__main__":
    result = lookup(sys.argv[1:])
    print(json.dumps(result, ensure_ascii=False))
    sys.exit(result.get("error", {}).get("code", 0))
