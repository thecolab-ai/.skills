#!/usr/bin/env python3
"""Canonical Python CLI for new-plymouth-events."""
from __future__ import annotations

import argparse
import json
import re
from datetime import datetime
from html import unescape
from pathlib import Path
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

SOURCE_URL = "https://npeventvenues.nz/Whats-On"
PUBLISHER = "New Plymouth District Council"
LICENCE = "© New Plymouth District Council. No open licence stated on What's On."


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


VENUES = ("Bowl of Brooklands", "Stadium Taranaki", "TSB Showplace", "TSB Stadium")
PAGE_SIZE = 12
MAX_PAGES = 6


def text(value):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", value)).split())


def dates(body):
    times = re.findall(r'<time datetime="([^"]+)">(.*?)</time>', body, re.S)
    if len(times) not in (1, 2) or len(times) != body.count("<time"):
        raise ValueError("unexpected event date layout")
    days = []
    for value, label in times:
        day = datetime.fromisoformat(value).date()
        full = f"{day.day} {day:%B %Y}"
        if text(label) != full and not (not days and len(times) == 2 and text(label) == full[:-5]):
            raise ValueError("visible and embedded event dates disagree")
        days.append(day.isoformat())
    if days[0] > days[-1]:
        raise ValueError("reversed event date range")
    return days


def event(card, source):
    paths = re.findall(r'<a class="c-list-block__item-link" href="(/whats-on/[^"?#]+)">', card)
    titles = re.findall(r'<h2 class="c-list-block__item-title">(.*?)</h2>', card, re.S)
    if len(paths) != 1 or len(titles) != 1 or not text(titles[0]):
        raise ValueError("missing event link or title")
    tags = [text(t) for t in re.findall(r'<span class="c-list-block__tag\b[^"]*">(.*?)</span>', card, re.S)]
    venues = [v for v in tags if v in VENUES]
    days = dates(card)
    return {"title": text(titles[0]), "venue": venues[0] if len(venues) == 1 else None,
            "tags": tags, "date": days[0], "last_listed_date": days[1] if len(days) == 2 else None,
            "event_url": "https://npeventvenues.nz" + paths[0], "listing_url": source}


def parse(page, number, url):
    if "</html>" not in page or 'c-list-block--event-page' not in page:
        raise ValueError("missing or incomplete event calendar")
    links = re.findall(r'<a class="c-pagination__link( is-current)?" href="' + re.escape(SOURCE_URL)
                       + r'\?page=(\d+)">(\d+)</a>', page)
    total = len(links) or 1
    if (total > MAX_PAGES or number > total or page.count('class="c-pagination__link') != len(links)
            or (not links and 'class="c-pagination' in page)
            or (links and [int(n) for flag, n, _ in links if flag] != [number])
            or any(n != str(i) or n != label for i, (_, n, label) in enumerate(links, 1))):
        raise ValueError("inconsistent or excessive event pagination")
    cards = re.findall(r'<li class="c-list-block__item [^"]*">(.*?)</li>', page, re.S)
    if (not cards or len(cards) != page.count('class="c-list-block__item-title"')
            or len(cards) != page.count('class="c-list-block__item-link"')
            or len(cards) > PAGE_SIZE or (number < total and len(cards) != PAGE_SIZE)
            or (not links and len(cards) == PAGE_SIZE)):
        raise ValueError("incomplete or empty event page")
    return [event(c, url) for c in cards], total


def calendar():
    records = []
    number = 1
    total = 1
    while number <= total:
        url = SOURCE_URL if number == 1 else f"{SOURCE_URL}?page={number}"
        page = nzfetch.fetch_text(url, allowed_hosts={"npeventvenues.nz"}, timeout=10)
        rows, count = parse(page, number, url)
        if number > 1 and total != count:
            raise ValueError("page count changed during retrieval")
        total = count
        records.extend(rows)
        number += 1
    if len({r["event_url"] for r in records}) != len(records):
        raise ValueError("repeated event link across calendar")
    if max(r["last_listed_date"] or r["date"] for r in records) < datetime.now(NZ).date().isoformat():
        raise ValueError("calendar contains only past events")
    return records, total


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = ArgumentParser(description="New Plymouth Event Venues listings", allow_abbrev=False)
    parser.add_argument("--venue", choices=VENUES)
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        records, pages = calendar()
        rows = [r for r in records if args.venue is None or args.venue in r["tags"]]
        unknown = sum(not r["venue"] for r in records)
        if not rows:
            raise InputError(f"No events tagged with this venue. {unknown} unknown venues. Programme unknown.")
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
        meta.update(pages=pages, paging_complete=True, total_listed=len(records), returned=len(rows),
                    unknown_venues=unknown, time_zone="Pacific/Auckland", page_updated=None,
                    note="Venue filters only match published tags. Date ranges do not imply daily performances. "
                         "Check event links for individual sessions and changes.")
    except (ValueError, nzfetch.FetchError) as exc:
        if isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError):
            code = 6 if str(exc).startswith(("HTTP 404 ", "HTTP 410 ")) else 5
        else:
            code = 2 if isinstance(exc, InputError) else 6
        if "--json" in argv:
            meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(code, str(exc), meta, retry_after=getattr(exc, "retry_after", None))))
        else:
            print(f"{exc} ({SOURCE_URL})", file=sys.stderr)
        return code
    if args.json:
        print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
    else:
        print(f"{PUBLISHER} | {len(rows)} of {len(records)} listings | {unknown} venues unknown | NZ dates | all {pages} pages")
        print(meta["note"])
        for row in rows:
            when = row["date"]
            if row["last_listed_date"]:
                when += " to " + row["last_listed_date"]
            print(f"{when} | {row['title']} | {', '.join(row['tags']) or 'Venue unknown'}\n{row['event_url']}")
        print(f"{SOURCE_URL} retrieved {meta['retrieved_at']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
