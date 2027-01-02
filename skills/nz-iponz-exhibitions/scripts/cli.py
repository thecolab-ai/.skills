#!/usr/bin/env python3
"""Industrial and international exhibitions notified in the IPONZ Journal since 2001."""
from __future__ import annotations

import argparse
import re
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from page_reader import blocks, content, table_rows  # noqa: E402
from runtime import InputError, Parser, answer, fetch_page, has_words, plain, positive, query_words, run  # noqa: E402

HOST = "www.iponz.govt.nz"
PAGE = "https://www.iponz.govt.nz/about-iponz/the-journal/notified-industrial-or-international-exhibitions/"
ABOUT = "https://www.iponz.govt.nz/about-iponz/the-journal/industrial-or-international-exhibition/"
OWNER = "Intellectual Property Office of New Zealand"
TERMS = ("Crown copyright, IPONZ. Free for personal or in-house use if accurate, current and acknowledged: "
         "https://www.iponz.govt.nz/about-iponz/copyright/")
HEADINGS = ["event name", "event location", "event dates", "journal number", "publication date"]
MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()


def read_date(text: str) -> str:
    """'27 November 2026', '27-Jun-25' or '31 October 25'."""
    m = re.fullmatch(r"(\d{1,2})[ -]([A-Za-z]{3,9})[ -](\d{4}|\d{2})", text.strip())
    if not m or m[2][:3].lower() not in MONTHS:
        raise ValueError(f"publication date {text!r} not understood")
    return date(int(m[3]) + (2000 if len(m[3]) == 2 else 0), MONTHS.index(m[2][:3].lower()) + 1, int(m[1])).isoformat()


def event_years(text) -> set:
    """Years written in the event dates: '27-28 February 2001', '26-Oct-18'. Empty if none can be read."""
    found = {int(y) for y in re.findall(r"(?<!\d)20\d\d(?!\d)", text or "")}
    short = re.search(r"-[A-Za-z]{3}-(\d\d)$", text or "")
    return found | ({2000 + int(short[1])} if short else set())


def parse(page: str):
    tables = [table_rows(node) for kind, node in blocks(content(page)) if kind == "table"]
    tables = [t for t in tables if t and [plain(c.text()) for c in t[0]] == HEADINGS]
    if len(tables) != 1 or len(tables[0]) < 2:
        raise ValueError(f"expected one table of notified exhibitions, found {len(tables)}")
    rows, skipped = [], []
    for number, cells in enumerate(tables[0][1:], 1):
        texts = [c.text() for c in cells]
        if len(texts) != 5 or not texts[0]:
            skipped.append(f"table row {number}: {' | '.join(texts)[:100]!r} not understood")
            continue
        try:
            published = read_date(texts[4])
        except ValueError:
            published = None
        rows.append({"event": texts[0], "location": texts[1] or None, "event_dates": texts[2] or None,
                     "journal": int(texts[3]) if re.fullmatch(r"\d{3,5}", texts[3]) else None,
                     "publication_date": published, "publication_text": texts[4] or None})
    if not rows:
        raise ValueError("no notified exhibition could be read. " + "; ".join(skipped[:3]))
    return rows, skipped


def show(args):
    if args.command == "search" and not (args.words or args.location or args.event_year or args.journal):
        raise InputError("give a name to search for, or --location, --event-year or --journal")
    listed, skipped = parse(fetch_page(PAGE, HOST))
    newest = max((r["publication_date"] for r in listed if r["publication_date"]), default=None)
    rows = listed
    if args.command == "search":
        words = " ".join(args.words)
        numbers = [r["journal"] for r in listed if r["journal"]]
        if args.journal and not min(numbers) <= args.journal <= max(numbers):
            raise InputError(f"Journal {args.journal} is outside the issues in this list, {min(numbers)} to {max(numbers)}")
        rows = [r for r in rows if (not words or has_words(words, r["event"]))
                and (not args.location or has_words(args.location, r["location"]))
                and (not args.journal or r["journal"] == args.journal)]
        if args.event_year:
            skipped = skipped + [f"{r['event']}: no year can be read from event dates {r['event_dates']!r}"
                                 for r in rows if not event_years(r["event_dates"])]
            rows = [r for r in rows if args.event_year in event_years(r["event_dates"])]
    shown = rows[:args.limit]
    notes = ["event_dates is the period as notified, which can be longer than the days open to visitors."]
    if not rows:
        notes = ["No entry matches. The list is compiled by IPONZ from its Journal. Absence from it settles no legal question.",
                 "Event names vary from year to year, so also try one distinctive word or the place."]
    odd = sum(1 for r in shown if not (r["publication_date"] and r["journal"] and r["event_dates"] and r["location"]))
    if odd:
        notes.append(f"{odd} of the entries shown have a blank or unreadable field, given as null.")
    for journal in sorted({r["journal"] for r in shown if r["journal"]}):
        dates = sorted({r["publication_date"] for r in listed if r["journal"] == journal and r["publication_date"]})
        if len(dates) > 1:  # one issue is published on one day, so one of these is a misprint
            notes.append(f"IPONZ's list gives Journal {journal} more than one publication date ({', '.join(dates)}), "
                         "so a date shown for it may be a misprint.")
    if len(rows) > len(shown):
        notes.append(f"Showing {len(shown)} of {len(rows)} matches. Raise --limit for more.")
    return answer(shown, source_url=PAGE, latest=newest, skipped=skipped, listed=len(listed), matched=len(rows),
                  truncated=len(rows) > len(shown), about_page=ABOUT, notes=notes)


def render(args, payload):
    meta = payload["meta"]
    print(f"IPONZ notified exhibitions: {meta['matched']} of {meta['listed']} entries match, {meta['returned']} shown")
    for row in payload["results"]:
        print(f"{row['event']} | {row['location'] or 'no location'} | event {row['event_dates'] or 'dates not given'} | "
              f"Journal {row['journal'] or 'not given'}, published {row['publication_date'] or row['publication_text'] or 'date not given'}")


def year(value):
    if not re.fullmatch(r"20\d\d", value):
        raise argparse.ArgumentTypeError(f"{value!r} is not a year such as 2027")
    return int(value)


def build_parser():
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    find = sub.add_parser("search", help="look up an exhibition by name, place, year or Journal number")
    find.add_argument("words", nargs="*", type=query_words, help="words in the event name")
    find.add_argument("--location", type=query_words, help="words in the event location")
    find.add_argument("--event-year", type=year, help="a year written in the event dates")
    find.add_argument("--journal", type=positive, help="IPONZ Journal number")
    latest = sub.add_parser("recent", help="the entries at the top of IPONZ's list, newest first")
    for command, limit in ((find, 50), (latest, 10)):
        command.add_argument("--limit", type=positive, default=limit, help=f"most entries to show (default {limit})")
        command.add_argument("--json", action="store_true", help="machine-readable output")
        command.set_defaults(handler=show)
    return parser


def main(argv=None):
    return run(argv, build_parser, render, source_url=PAGE, publisher=OWNER, licence=TERMS)


if __name__ == "__main__":
    raise SystemExit(main())
