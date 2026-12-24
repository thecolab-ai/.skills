#!/usr/bin/env python3
"""Canonical Python CLI for northland-mooring-listings."""
from __future__ import annotations

import argparse
import html
import re
import unicodedata
from pathlib import Path
import json
import sys

from provenance import error_envelope, provenance, result_envelope
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch

SOURCE_URL = "https://www.nrc.govt.nz/maritime/moorings/moorings-for-sale-or-rent-listings/"
PUBLISHER = "Northland Regional Council"
LICENCE = "Northland Regional Council copyright. Commercial reproduction requires permission."


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


SCOPE = ("Showing: All Sale Types, All Locations, Price $0 to $100,000, "
         "Vessel Length: All Lengths, Age: All Sort by: Most Recent")
NOTE = ("Council index only. Listing dates, freshness and availability unknown. "
        "Vessel sizes are advertised, not verified limits. GST status unknown.")
OFFERS = {"For Sale": ["sale"], "For Rent": ["rent"], "For Sale and Rent": ["sale", "rent"]}


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def price_fields(fragment, offer):
    values = {"sale": None, "rent": None}
    parts = re.findall(r'<div(?: class="m-pricevalue")?>(.*?)</div>', fragment, re.S)
    if len(parts) != len(OFFERS[offer]) or " ".join(map(clean, parts)) != clean(fragment):
        raise ValueError("Missing or extra price in mooring ad")
    for part in parts:
        value = clean(part)
        if re.fullmatch(r"NZ\$[1-9]\d*(?:\.\d{2})?", value):
            field = "sale"
        elif re.fullmatch(r"NZ\$[1-9]\d*(?:\.\d{2})? / (?:Day|Week|Month|Year)", value):
            field = "rent"
        elif re.fullmatch(r"(?:Sale|Rent) by Negi?otiation", value):
            field = value.split()[0].lower()
        else:
            raise ValueError("Unrecognised price or rental period")
        if field not in OFFERS[offer] or values[field] is not None:
            raise ValueError("Price conflicts with offer type")
        values[field] = value
    return values


def parse_ad(link, block, page):
    url = html.unescape(link)
    ad = re.fullmatch(re.escape(SOURCE_URL) + rf"\?&page={page}&mooringid=([0-9]+)", url)
    headings = re.findall(r'<h3 class="m-title m-saletype m-[a-z]+">Mooring ([0-9]+)<br>'
                          r'([^<>]+)<br>([^<>]+)</h3>', block)
    fields = re.findall(r'<div class="m-\w+ m-row"><span class="m-label">([^<>]+)</span>([^<>]+)</div>', block)
    prices = re.findall(r'<div class="m-price">(.*?)</div>\s*</div>\s*$', block, re.S)
    if (not ad or len(headings) != 1 or len(prices) != 1 or block.count('class="m-price"') != 1
            or [clean(label) for label, _ in fields] != ["Location:", "Mooring No:", "Vessel:"]):
        raise ValueError("Incomplete mooring listing")
    number, location, offer = map(clean, headings[0])
    place, code, vessel = (clean(value) for _, value in fields)
    if (not location or location != place or number != code or offer not in OFFERS
            or not re.fullmatch(r"\d+(?:\.\d+)?m \(\d+ft\)", vessel)):
        raise ValueError("Changed or conflicting mooring details")
    return dict(number=number, location=location, offer=offer, advertised_vessel=vessel,
                **price_fields(prices[0], offer), listing_id=ad[1], url=url, page=page, listed_date=None)


def parse_page(document, page, offset):
    counts = re.findall(r"Showing\s+(\d+)\s+to\s+(\d+)\s+of\s+(\d+)", document)
    active = re.findall(r'<li class="page-item active"><a [^>]+>(\d+)</a>', document)
    scope = re.findall(r'<div class="showing">(.*?)</div>', document, re.S)
    if ("</html>" not in document or len(counts) != 2 or counts[0] != counts[1]
            or active != [str(page)] * 2 or list(map(clean, scope)) != [SCOPE]):
        raise ValueError("Missing or changed NRC results, filters or paging")
    start, end, total = map(int, counts[0])
    cards = re.findall(r'<a href="([^"]+)" class="mooring-item">(.*?)</a>', document, re.S)
    empty = page == 1 and start == end == total == 0 and not cards
    if ((not empty and (not cards or start != offset + 1 or end != offset + len(cards))) or end > total
            or document.count('class="mooring-item"') != len(cards)
            or document.count('class="m-title m-saletype') != len(cards)):
        raise ValueError("Incomplete or overlapping NRC listings")
    expected = (f'href="{SOURCE_URL}?&amp;page={page+1}#mooringheader"' if end < total else None)
    next_links = re.findall(r'(<li class="page-item PagedList-skipToNext[^"]*">.*?</li>)', document)
    if len(next_links) != 2 or not all((expected in link if expected else 'disabled"' in link and 'href=' not in link)
                                      for link in next_links):
        raise ValueError("Unexpected next page link")
    if empty:
        empty_page.check(document, notice="Showing 0 to 0 of 0")
    elif end == total:
        empty_page.no_next_page(document)
    return [parse_ad(url, block, page) for url, block in cards], total


def all_ads():
    results, seen, total = [], set(), None
    for page in range(1, 21):
        url = SOURCE_URL + (f"?&page={page}" if page > 1 else "")
        data = nzfetch.fetch_text(url, allowed_hosts={"www.nrc.govt.nz"}, timeout=14, same_page=True)
        batch, count = parse_page(data, page, len(results))
        if total is not None and total != count:
            raise ValueError("Listing total changed while paging")
        total = count
        for row in batch:
            if row["listing_id"] in seen:
                raise ValueError("Repeated listing while paging")
            seen.add(row["listing_id"])
            results.append(row)
        if len(results) == total:
            return results, page
    raise ValueError("NRC results exceed 20-page safety limit")


def lookup(argv):
    parser = ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--location", help="part of a harbour or bay name")
    parser.add_argument("--number", help="exact mooring number")
    parser.add_argument("--offer", choices=["rent", "sale"])
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = plain(args.location or "")
        if args.location is not None and not any(c.isalnum() for c in term):
            raise InputError("Supply a location or omit --location")
        if args.number is not None and not re.fullmatch("[0-9]+", args.number):
            raise InputError("Supply a numeric mooring number")
        ads, pages = all_ads()
        selected = [r for r in ads if term in plain(r["location"])
                    and (not args.number or r["number"] == args.number)
                    and (not args.offer or r[args.offer] is not None)]
        if ads and not selected:
            raise InputError("No matching NRC ad within the listed price range. Availability unknown.")
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
        meta.update(total=len(ads), returned=len(selected), pages=pages, paging_complete=True,
                    currency="NZD", scope=SCOPE, data_date=None,
                    note=NOTE + (" No ads listed in this scope. Availability unknown." if not ads else ""),
                    time_zone="Pacific/Auckland", attribution_url="https://www.nrc.govt.nz/")
        return result_envelope(selected, meta)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        hint = " Try a home connection." if isinstance(exc, nzfetch.Blocked) else ""
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}{hint}",
                              provenance(SOURCE_URL, PUBLISHER, licence=LICENCE), retry_after=exc.retry_after)
    except ValueError as exc:
        code, message = 6, str(exc)
    return error_envelope(code, message, provenance(SOURCE_URL, PUBLISHER, licence=LICENCE))


def main(argv):
    payload = lookup(argv)
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], file=sys.stderr)
    else:
        print("{licence} {attribution_url}\n{source_url}\n{returned} of {total} ads | {pages} pages | "
              "retrieved {retrieved_at}\n{scope}\n{note}".format(**payload["meta"]))
        for row in payload["results"]:
            print(row["number"], row["location"], "|", row["advertised_vessel"], "|", row["offer"],
                  "|", " | ".join(row[k] for k in ("sale", "rent") if row[k]), "|", row["url"])
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
