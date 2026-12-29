#!/usr/bin/env python3
"""Canonical Python CLI for auckland-moorings."""
from __future__ import annotations

import argparse
from collections import Counter
import html
import re
import unicodedata
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit
import json
import sys

from provenance import error_envelope, provenance, result_envelope
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import unstruck_prices, visible_html
import nztime  # noqa: E402

SOURCE_URL = "https://at.govt.nz/maritime-safety/moorings/moorings-for-sale-or-rent"
PUBLISHER = "Auckland Transport"
LICENCE = "Auckland Transport copyright, personal non-commercial access. See source terms."


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


NOTE = ("Advertisements may be old. Availability is unknown. The listing heading and price "
        "can conflict. Keep both as published. Null fields are unknown.")
HEADINGS = {"For sale", "For rent", "For sale or rent", "For rent or sale"}
FIELDS = {"Mooring number", "Price", "Rent price", "Location", "Date listed",
          "Mooring licensed for", "Last inspection", "Chart datum"}
IGNORED = {"GPS Coordinates", "Owner", "Phone", "Email", "Description", "Comments", ""}


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def normalise(value):
    return plain(value)


def parse_table(table, area):
    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    if len(rows) != table.count("<tr"):
        raise ValueError("Incomplete mooring rows")
    if rows and text(rows[0]) == "Mooring listing details":
        rows = rows[1:]
    if not rows or text(rows[0]) not in HEADINGS:
        raise ValueError("Missing or unexpected mooring heading or rows")
    values = {}
    for row in rows[1:]:
        cells = re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", row, re.S)
        if len(cells) != 2 or len(cells) != len(re.findall(r"<t[dh]\b", row)):
            raise ValueError("Changed mooring table layout")
        key = text(cells[0])
        if key in IGNORED:
            continue
        if key not in FIELDS or key in values:
            raise ValueError("Changed or repeated mooring field")
        values[key] = text(cells[1]) or None
    prices = values.keys() & {"Price", "Rent price"}
    if (len(prices) != 1 or not values.get("Location")
            or not re.fullmatch(r"[A-Z]+[0-9]+", values.get("Mooring number") or "")):
        raise ValueError("Incomplete mooring listing")
    price_label, = prices
    return {"area": area, "number": values["Mooring number"], "location": values["Location"],
            "heading": text(rows[0]), "price_label": price_label, "price": values[price_label],
            "licensed_for": values.get("Mooring licensed for"), "last_inspection": values.get("Last inspection"),
            "chart_datum": values.get("Chart datum"), "date_listed": values.get("Date listed")}


def parse(document, today):
    document = visible_html(document, prices=True)
    unstruck_prices(document)
    document = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", document, flags=re.I | re.S)
    modified = re.findall(r'<meta name="modified" content="([^"]+)"', document)
    listing = re.findall(r'Locations of moorings available for sale or rent</h2>\s*'
                         r'<at-accordion\s[^>]*>(.*?)</at-accordion>', document, re.S)
    if len(modified) != 1 or len(listing) != 1 or "</html>" not in document or "\ufffd" in document:
        raise ValueError("Missing or incomplete moorings page")
    edited = datetime.strptime(modified[0], "%d/%m/%Y %I:%M:%S %p").date()
    if edited > today:
        raise ValueError("Listings page is future dated")
    sections = re.findall(r"<at-accordion-section>(.*?)</at-accordion-section>", listing[0], re.S)
    if (not sections or len(sections) != listing[0].count("<at-accordion-section")
            or len(sections) != listing[0].count("</at-accordion-section>")
            or len(sections) != listing[0].count("<at-accordion-panel")
            or re.search(r"""show more|load more|rel\s*=\s*['"]?next|(?:[?&]|&amp;)page=""", document, re.I)):
        raise ValueError("Unexpected pagination or incomplete mooring areas")
    rows, empty, areas, skipped = [], [], set(), []
    counts = Counter()
    for section in sections:
        pair = re.search(r'<at-accordion-toggle toggle-id="([^"]+)" panel-id="([^"]+)">([^<]+)'
                         r'</at-accordion-toggle>\s*<at-accordion-panel toggle-id="\1" panel-id="\2">'
                         r'(.*?)</at-accordion-panel>', section, re.S)
        if not pair or not text(pair[3]):
            raise ValueError("Missing or mismatched mooring area")
        area = text(pair[3])
        if area in areas:
            raise ValueError("Repeated mooring area")
        areas.add(area)
        tables = re.findall(r"<table\b[^>]*>(.*?)</table>", pair[4], re.S)
        if (len(tables) != section.count("<table") or len(tables) != section.count("</table>")
                or section.count("Mooring number") != sum(t.count("Mooring number") for t in tables)):
            raise ValueError("Incomplete mooring table")
        if not tables:
            if re.search(r"<[^>]*\shidden(?:\s|=|>)", pair[4], re.I):
                raise ValueError("Hidden content in empty mooring area")
            # AT shortens these headings in its published empty-area paragraphs.
            place = {"Buckleton Beach": "Buckleton Bay", "Picnic Bay - Waiheke Island": "Picnic Bay",
                     "Rocky Bay - Waiheke Island": "Rocky Bay"}.get(area, area)
            message = text(pair[4])
            named = re.fullmatch(r"There are no moorings (?:currently )?listed for sale or rent in (.+?)\.?", message)
            if message != "No listings" and (not named or named[1] not in (area, place)):
                raise ValueError("Missing mooring listings or empty-area message")
            empty.append((area, named[1] if named else area))
        elif re.search("No listings|There are no moorings", text(pair[4]), re.I):
            raise ValueError("Conflicting mooring listings")
        for index, table in enumerate(tables, 1):
            try:
                ad = parse_table(table, area)
            except ValueError:
                # Count identifiable numbers even on bad ads. Only inspect
                # labelled number cells, never free text or contact fields.
                numbers = set()
                for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S):
                    cells = re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", row, re.S)
                    if len(cells) == 2 and text(cells[0]) == "Mooring number":
                        number = text(cells[1])
                        if re.fullmatch(r"[A-Z]+[0-9]+", number):
                            numbers.add(number)
                counts.update(numbers)
                label = f"{area} ad {index}"
                skipped.append(f"{label} ({', '.join(sorted(numbers))})" if numbers else label)
            else:
                counts[ad["number"]] += 1
                rows.append(ad)
    skipped.extend(f"{r['area']} ({r['number']}, duplicate)" for r in rows if counts[r["number"]] > 1)
    rows = [r for r in rows if counts[r["number"]] == 1]
    if skipped and not rows:
        raise ValueError(f"No verifiable ads. Skipped {len(skipped)}: " + ", ".join(skipped))
    if empty and re.search(r"unavailable|unable to load|could not load|under maintenance", text(document), re.I):
        raise ValueError("Unavailable mooring area")
    return rows, edited.isoformat(), empty, skipped


def fetch_page(url):
    body, _, final_url = nzfetch.fetch_bytes(url, allowed_hosts=["at.govt.nz"], timeout=10)
    final = urlsplit(final_url)
    expected = urlsplit(url)
    if (final.scheme != "https" or final.netloc.lower() not in (expected.netloc, expected.netloc + ":443")
            or final.path.removesuffix("/") != expected.path or final.query):
        raise ValueError("Unexpected redirect away from the requested page")
    return body.decode("utf-8", "replace")


def lookup(argv):
    parser = ArgumentParser(description="Auckland mooring advertisements")
    search = parser.add_subparsers(required=True).add_parser("search")
    filters = search.add_mutually_exclusive_group()
    filters.add_argument("--area", help="part of bay, area or location")
    filters.add_argument("--number", help="exact mooring identifier, including leading zeros")
    search.add_argument("--json", action="store_true")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        key = normalise(args.area or "").strip()
        if (args.area is not None and not key) or (args.number is not None and not args.number.strip()):
            raise InputError("Supply a non-empty area or number")
        document = fetch_page(SOURCE_URL)
        rows, edited, empty, skipped = parse(document, nztime.now().date())
        note = NOTE
        if (nztime.now().date() - datetime.fromisoformat(edited).date()).days > 31:
            note = "Listing over 31 days old. " + note
        selected = rows
        if args.number:
            selected = [r for r in rows if r["number"] == args.number.strip().upper()]
            if rows:
                empty = []
        if args.area:
            selected = [r for r in rows if key in normalise(r["area"]) or key in normalise(r["location"])]
        empty = [area if key in normalise(area) else f"{area} ({place})"
                 for area, place in empty if key in normalise(area) or key in normalise(place)]
        if skipped:
            detail = f"Skipped {len(skipped)} ads: " + ", ".join(skipped)
            if not selected:
                raise ValueError("An unreadable ad may match. " + detail)
            note += " Partial results. " + detail
        if empty:
            note = "No moorings listed in " + ", ".join(empty) + ". " + note
        elif not rows:
            note = "No moorings listed. " + note
        elif not selected:
            raise InputError("No matching advertisements. Check the area or mooring number.")
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE, latest_data=edited)
        meta.update(total_listed=len(rows) + len(skipped), total=len(selected), paging_complete=not skipped,
                    time_zone="Pacific/Auckland", currency="NZD", note=note)
        if skipped:
            meta.update(partial=True, skipped_count=len(skipped), skipped_ads=skipped)
        return result_envelope(selected, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, str(exc), meta)


def main(argv):
    result = lookup(argv)
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        meta = result["meta"]
        print("© {publisher} | {total} of {total_listed} ads | modified {latest_data} NZ | NZD"
              "\n{source_url} | retrieved {retrieved_at}\n{note}".format(**meta))
        for row in result["results"]:
            print("\n{number} | {area} | {location} | {heading}\n{price_label} | {price}\n"
                  "Licensed for {licensed_for} | Chart datum {chart_datum}\n"
                  "Last inspection {last_inspection} | Listed {date_listed}".format(
                      **{k: v or "unknown" for k, v in row.items()}))
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
