#!/usr/bin/env python3
"""Canonical Python CLI for nz-east-coast-airport-parking."""
from __future__ import annotations

import argparse
import json
import re
from datetime import datetime
from urllib.parse import urlsplit
from html import unescape
from pathlib import Path
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

NPE = "https://hawkesbay-airport.co.nz/parking-your-car/"
GIS = "https://gisborneairport.nz/parking-and-transport/car-parking"
SITES = {
    "napier": (NPE, "Hawke’s Bay Airport", "© Hawke’s Bay Airport. No open licence found."),
    "gisborne": (GIS, "Gisborne Airport", "© Gisborne Airport. All rights reserved."),
}
PRICE = r"\$[0-9]+(?:\.[0-9]{2})?"
NAPIER_BANDS = ["Under 15 mins", "Under 30 mins", "Hourly rate", "Daily maximum. (days 1 to 5)", "Day 6 onwards"]
GISBORNE_BANDS = ["0 to 20 minutes", "21 to 40 minutes", "41 to 60 minutes", "1 to 2 hours",
                  "2 to 3 hours", "3 to 12 hours", "12 to 24 hours", "Each additional day"]


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


def text(html):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", html)).split())


def elements(tag, html):
    parts = re.findall(rf"<{tag}\b[^>]*>(.*?)</{tag}>", html, re.S)
    if not parts or len(parts) != len(re.findall(rf"<{tag}\b", html)):
        raise ValueError(f"missing or incomplete parking {tag}")
    return parts


def cells(row, tag="td"):
    return [text(c) for c in elements(tag, row)]


def napier(page):
    updated, = re.findall(r'<meta property="article:modified_time" content="([^"]+)"', page)
    stamp = datetime.fromisoformat(updated.replace("Z", "+00:00"))
    if stamp.tzinfo is None or stamp > datetime.now(NZ):
        raise ValueError("Invalid page timestamp")
    before, table = page.split('<div class="parking-table data-table">')
    heading, *blocks = table.partition('A surcharge of')[0].split('<div class="row">')
    if (text(heading) != "P120 Main Car Park" or len(blocks) != len(NAPIER_BANDS)
            or table.count("data-column-title=") != 2 * len(blocks)):
        raise ValueError("Changed car parks or incomplete rates")
    results = []
    for i, block in enumerate(blocks):
        band, = re.findall(r'<div class="title">([^<]+)</div>', block)
        pair = re.findall(r'<div data-column-title="([^"]+)">([^<]+)</div>', block)
        if (text(band) != NAPIER_BANDS[i] or [k for k, _ in pair] != ["P120/short stay", "Main/All day"]):
            raise ValueError("Changed duration or rate columns")
        patterns = ("Free", "Free") if i == 0 else ("N/A", PRICE + "/day") if i == 4 else (PRICE, PRICE)
        for (park, value), pattern in zip(pair, patterns):
            if not re.fullmatch(pattern, text(value)):
                raise ValueError("Missing or unexpected rate")
            results.append(dict(car_park=park, band=text(band), fee=text(value)))
    intro = text(before)
    sur, = re.findall(r">(A surcharge of [^<]+)</p>", table)
    override, = re.findall(r"<p>(Where there is a discrepancy [^<]+)</p>", table)
    key_terms = ["P120 – Short stay, up to 2 hours", "Main Car Park – all other vehicle parking",
                 "In both car parks, there is no charge if you stay under 15 minutes.",
                 "cash is no longer available as a payment option."]
    if (not all(rule in intro for rule in key_terms)
            or not re.search(r"[0-9]+(?:\.[0-9]+)?% will be applied to Visa & Mastercard payments", text(sur))
            or "Pay Station is the correct amount" not in override):
        raise ValueError("Changed short stay limit, free period or payment conditions")
    return results, [*key_terms, text(sur), text(override)], updated


def gisborne(page):
    table, = elements("table", page)
    rows = elements("tr", table)
    if len(rows) != len(GISBORNE_BANDS) or "colspan" in table or "rowspan" in table or "<th" in table:
        raise ValueError("Changed parking fee table")
    results = []
    for i, row in enumerate(rows):
        band, price = cells(row)
        labels = re.findall(r'class="parking-fee__([^"]+)"', row)
        pattern = "FREE" if i == 0 else PRICE + ("/day" if i == len(rows) - 1 else "")
        if labels != ["title", "fee"] or band != GISBORNE_BANDS[i] or not re.fullmatch(pattern, price):
            raise ValueError("Unrecognised fee or duration")
        results.append(dict(car_park="Public car park", band=band, fee=price))
    notes, = re.findall(r'<div class="parking-fees__supplemental">(.*?)</div>', page, re.S)
    notes = text(notes)
    gst = "These charges include GST."
    if ("first 20 minutes are free" not in page or gst not in page or not re.search(PRICE + " administration fee", notes)
            or not all(k in notes for k in ("Lost car park tickets", "maximum stay", "prior arrangement", "towed."))):
        raise ValueError("Missing GST, lost ticket or stay conditions")
    return results, [gst, notes], None


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = ArgumentParser(description="East Coast airport parking rates", allow_abbrev=False)
    parser.add_argument("airport", choices=SITES, type=str.lower)
    parser.add_argument("--json", action="store_true")
    url, owner, licence = NPE, "Hawke’s Bay Airport and Gisborne Airport", None
    try:
        args = parser.parse_args(argv)
        url, owner, licence = SITES[args.airport]
        page = nzfetch.fetch_text(url, allowed_hosts={urlsplit(url).hostname}, timeout=12, same_page=True)
        if "</html>" not in page or "pagination" in page:
            raise ValueError("incomplete or paginated parking rates")
        empty_page.no_next_page(page)
        rows, rules, stamp = (napier if url == NPE else gisborne)(page)
        meta = provenance(url, owner, licence=licence, latest_data=stamp)
        meta.update(currency="NZD", time_zone="Pacific/Auckland", total=len(rows), returned=len(rows),
                    paging_complete=True, effective_date=None, page_modified=stamp, conditions=rules,
                    note="Posted bands only. Fee effective date, current validity and exact boundary charges unknown.")
    except (ValueError, nzfetch.FetchError) as exc:
        if isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError):
            code = 6 if str(exc).startswith(("HTTP 404 ", "HTTP 410 ")) else 5
        else:
            code = 2 if isinstance(exc, InputError) else 6
        if "--json" in argv:
            meta = provenance(url, owner, licence=licence)
            print(json.dumps(error_envelope(code, str(exc), meta, retry_after=getattr(exc, "retry_after", None))))
        else:
            print(f"{exc} ({url})", file=sys.stderr)
        return code
    if args.json:
        print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
    else:
        print(licence)
        print(f"{owner} | NZD | {len(rows)} rows | page modified {stamp or 'unknown'}")
        print(*rules, meta["note"], sep="\n")
        for r in rows:
            print(f"{r['car_park']} | {r['band']} | {r['fee']}")
        print(f"{url} retrieved {meta['retrieved_at']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
