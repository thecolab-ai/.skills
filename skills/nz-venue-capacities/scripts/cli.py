#!/usr/bin/env python3
"""Cocktail, dining, theatre and meeting capacities that venues publish on NZ Venues."""
from __future__ import annotations

import argparse
import html
import re
import time
from datetime import datetime, timezone

from runtime import InputError, Parser, answer, fetch, has_words, nzfetch, plain, positive, query_words, run

HOST = "nzvenues.co.nz"
PAGE = "https://nzvenues.co.nz/capacities"
SITEMAP = "https://nzvenues.co.nz/sitemap.xml"
OWNER = "NZ Venues (Fable NZ Ltd)"
TERMS = ("NZ Venues states no reuse licence. Its terms bar people under 18 from using the service and give no "
         "warranty: https://nzvenues.co.nz/terms-and-conditions")
AGENT = {"User-Agent": "nz-venue-capacities/1.0 (read-only venue lookup bot)"}
LAYOUTS = ["cocktail", "dining", "theatre", "meeting"]
HEADINGS = ["name", "location", *LAYOUTS, "spaces"]


def read(url: str, accept: str, ending: str) -> str:
    """One page of the site. Its bot protection answers now and then, and that is never retried here."""
    try:
        text = fetch(url, HOST, 5_000_000, accept=accept, expect_json=False, headers=AGENT,
                     browser_headers=False).decode("utf-8")
    except nzfetch.FetchError as exc:
        if getattr(exc, "status", None) == 415:
            raise nzfetch.Blocked("the site's bot protection refused this request (HTTP 415). Try again later") from exc
        raise
    if not text.rstrip().endswith(ending):
        raise ValueError(f"the reply from {url} is cut short")
    return text


def cells(row: str, tag: str) -> list:
    return [" ".join(html.unescape(re.sub(r"<[^>]*>", "", c)).split())
            for c in re.findall(rf"<{tag}\b[^>]*>(.*?)</{tag}>", row, re.S)]


def parse(page: str):
    """Every venue row in the capacity table, and the rows that could not be read."""
    table = re.search(r'<table\b[^>]*id="capacity-index-table"[^>]*>(.*?)</table>', page, re.S)
    if not table:
        raise ValueError("the capacity table is not on the page")
    head, _, body = table[1].partition("</thead>")
    if [plain(h) for h in cells(head, "th")] != HEADINGS:
        raise ValueError("the capacity table has different columns")
    venues, skipped = [], []
    for number, row in enumerate(re.findall(r"<tr\b[^>]*>(.*?)</tr>", body, re.S), 1):
        values, link = cells(row, "td"), re.search(r'<a\b[^>]*href="(/[a-z0-9-]+-venue/[^"/?#\s]+)"', row)
        label = values[0] if values and values[0] else f"row {number}"
        if len(values) != len(HEADINGS) or not all(values[:2]) or not link:
            skipped.append(f"{label}: name, location, link or columns missing")
            continue
        if not all(re.fullmatch(r"\d{1,3}(,\d{3})+|\d{1,6}", v) for v in values[2:]):
            skipped.append(f"{label}: capacities not understood ({', '.join(values[2:])})")
            continue
        numbers = dict(zip(HEADINGS[2:], (int(v.replace(",", "")) for v in values[2:])))
        venues.append({"name": values[0], "location": values[1],
                       # The site prints 0 for a layout the venue gives no figure for.
                       **{layout: numbers[layout] or None for layout in LAYOUTS},
                       "printed_as_zero": [layout for layout in LAYOUTS if not numbers[layout]],
                       "spaces": numbers["spaces"] or None, "url": f"https://{HOST}{link[1]}", "page_changed_at": None})
    if not venues:
        raise ValueError("no venue could be read from the capacity table. " + "; ".join(skipped[:3]))
    return venues, skipped


def page_dates(text: str) -> dict:
    """Venue page address to the UTC time the site map says it last changed."""
    dates = {}
    for entry in re.findall(r"<url>(.*?)</url>", text, re.S):
        address = re.search(r"<loc>\s*(.*?)\s*</loc>", entry, re.S)
        changed = re.search(r"<lastmod>\s*(.*?)\s*</lastmod>", entry, re.S)
        if address and re.fullmatch(rf"https://{re.escape(HOST)}/[a-z0-9-]+-venue/[^/\s]+", html.unescape(address[1])):
            try:
                when = datetime.fromisoformat(changed[1]).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            except (TypeError, ValueError):
                when = None
            dates[html.unescape(address[1])] = when
    if not dates:
        raise ValueError("the site map lists no venue pages")
    return dates


def load():
    venues, skipped = parse(read(PAGE, "text/html,*/*;q=0.8", "</html>"))
    time.sleep(1)
    try:
        dates = page_dates(read(SITEMAP, "application/xml,*/*;q=0.8", "</urlset>"))
    except (nzfetch.FetchError, ValueError) as exc:
        return venues, skipped + [f"page dates and the check for missing venues: {exc}"]
    for venue in venues:
        venue["page_changed_at"] = dates.get(venue["url"])
    # The site map lists the same venues, so it shows whether the table was complete.
    absent = sorted(set(dates) - {v["url"] for v in venues})
    if len(absent) > len(skipped):  # a row skipped above is absent too
        skipped.append(f"{len(absent)} venues in the site map are not in the table: "
                       + ", ".join(absent[:5]) + (" and more" if len(absent) > 5 else ""))
    return venues, skipped


def newest(venues):
    return max((v["page_changed_at"] for v in venues if v["page_changed_at"]), default=None)


def search(args):
    venues, skipped = load()
    labels = sorted({v["location"] for v in venues}, key=plain)
    if args.location:
        wanted = [label for label in labels if plain(label) == plain(args.location)]
        if not wanted:
            raise InputError(f"{args.location!r} is not a location on NZ Venues. Choose from: {', '.join(labels)}")
        scope = [v for v in venues if v["location"] == wanted[0]]
    else:
        scope = venues
    if args.words:
        scope = [v for v in scope if has_words(" ".join(args.words), v["name"])]
    least = {layout: getattr(args, f"min_{layout}") for layout in LAYOUTS if getattr(args, f"min_{layout}")}
    unknown = [v["name"] for v in scope if any(v[layout] is None for layout in least)
               and all(v[layout] is None or v[layout] >= n for layout, n in least.items())]
    rows = [v for v in scope if all(v[layout] is not None and v[layout] >= n for layout, n in least.items())]
    if args.sort != "name":
        rows = sorted(rows, key=lambda v: -(v[args.sort] or 0))
    notes = ["Figures the site shows for each venue, in people. Confirm with the venue. "
             "Not availability, prices or fire-safety limits.",
             "The table can differ from the room list on a venue's own page, either way. Open the venue's url before "
             "ruling it in or out."]
    if unknown:
        notes.append(f"{len(unknown)} more venues show 0 for a layout asked about, which may mean no figure was given: "
                     + ", ".join(unknown[:10]) + (" and more" if len(unknown) > 10 else ""))
    if len(rows) > args.limit:
        notes.append(f"Showing {args.limit} of {len(rows)} matches. Raise --limit for more.")
    return answer(rows[:args.limit], source_url=PAGE, latest=newest(venues), skipped=skipped, matched=len(rows),
                  truncated=len(rows) > args.limit, venues_read=len(venues), no_figure_left_out=len(unknown),
                  unit="people", notes=notes)


def locations(args):
    venues, skipped = load()
    rows = [{"location": label, "venues": sum(v["location"] == label for v in venues)}
            for label in sorted({v["location"] for v in venues}, key=plain)]
    return answer(rows, source_url=PAGE, latest=newest(venues), skipped=skipped, venues_read=len(venues))


def render(args, payload):
    meta = payload["meta"]
    if args.command == "locations":
        for row in payload["results"]:
            print(f"{row['location']}: {row['venues']}")
        return
    print(f"NZ Venues: {meta['matched']} venues match, {meta['returned']} shown ({meta['venues_read']} read)")
    for row in payload["results"]:
        print(f"{row['name']} ({row['location']}) | "
              + " | ".join(f"{layout} {row[layout] or 'no figure'}" for layout in LAYOUTS)
              + f" | {row['spaces'] or 'unknown number of'} space{'' if row['spaces'] == 1 else 's'}"
              + f" | page changed {(row['page_changed_at'] or 'date unknown')[:10]}")
        print(f"    {row['url']}")


def build_parser():
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    find = sub.add_parser("search", help="venues by name, location and least capacity")
    find.add_argument("words", nargs="*", type=query_words, help="words in the venue's name")
    find.add_argument("--location", type=query_words, help="one location label, as listed by the locations command")
    for layout in LAYOUTS:
        find.add_argument(f"--min-{layout}", type=positive, metavar="PEOPLE", help=f"publishes a {layout} capacity of at least this")
    find.add_argument("--sort", choices=["name", *LAYOUTS], default="name", help="by name (default) or largest first for a layout")
    find.add_argument("--limit", type=positive, default=20, help="most venues to show (default 20)")
    find.set_defaults(handler=search)
    places = sub.add_parser("locations", help="location labels and how many venues each has")
    places.set_defaults(handler=locations)
    for command in (find, places):
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def main(argv=None):
    return run(argv, build_parser, render, source_url=PAGE, publisher=OWNER, licence=TERMS)


if __name__ == "__main__":
    raise SystemExit(main())
