#!/usr/bin/env python3
"""Read Auckland Thoroughbred Racing event dates and advertised times."""
import argparse
import html
import json
import re
import sys
from datetime import datetime
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

SITE = "https://www.aucklandracing.co.nz/"
CALENDAR = SITE + "racedays-events/"
OWNER = "Auckland Thoroughbred Racing"
VENUES = {"ellerslie": "Ellerslie Racecourse", "pukekohe": "Pukekohe Park"}
NOTE = ("Published programme only. Times approximate and subject to change. "
        "Update date, completeness and cancellations unknown.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(s):
    return " ".join(html.unescape(s).split())


def fetch(url):
    page = nzfetch.fetch_text(url, allowed_hosts=["www.aucklandracing.co.nz"], timeout=14, max_bytes=1500000, same_page=True)
    if (re.findall(r'rel="canonical" href="([^"]+)"', page) != [url] or "</html>" not in page
            or "\ufffd" in page or re.search("page-numbers|load more", page, re.I)):
        raise ValueError("Incomplete, wrong or paged race day listing")
    empty_page.no_next_page(page)
    return page


def meetings(page):
    items = re.findall(r'<li class="event_wrapper js-event-item" data-event="([^"]+)">(.*?)</li>', page, re.S)
    if not items or len(items) != page.count('class="upcoming_item__title"') or len(items) != page.count("js-event-item"):
        raise ValueError("Missing or incomplete race days")
    rows = []
    for key, card in items:
        if key not in VENUES or f'href="/{key}/"' not in card:
            raise ValueError("Unknown racecourse")
        short, = re.findall(r'class="upcoming_item__header_date">([^<]+)</div>', card)
        full, = re.findall(r'class="upcoming_item__date">([^<]+)</div>', card)
        day = datetime.strptime(clean(full), "%d %B %Y").date()
        if day != datetime.strptime(clean(short), "%d %b %Y").date():
            raise ValueError("Conflicting calendar dates")
        (url, name), = re.findall(r'<h3 class="upcoming_item__title">\s*<a href="([^"]+)">([^<]+)</a>', card)
        if not re.fullmatch(re.escape(SITE) + r"racedays/[a-z0-9-]+/", url) or not clean(name):
            raise ValueError("Changed race day name or link")
        rows.append(dict(name=clean(name), date=day.isoformat(), venue=VENUES[key], url=url))
    if len({r["url"] for r in rows}) != len(rows):
        raise ValueError("Duplicate meeting link")
    return rows


def detail(page, row):
    title, = re.findall(r'<h1 class="event_single_preview__title">([^<]+)</h1>', page)
    values = re.findall(r'event_single_preview__item_(?:subtitle|title|text)">([^<]*)</div>', page)
    when, date_text, times, opening, race, where, venue = map(clean, values)
    if ([when, times, where] != ["When", "Start times", "Where"] or clean(title) != row["name"]
            or datetime.strptime(date_text, "%d %B %Y").date().isoformat() != row["date"] or venue != row["venue"]):
        raise ValueError("Race day header and calendar disagree")
    for value, prefix in ((opening, "(?:Gates open|Grandstand opens) at"), (race, "First race starts at")):
        if not re.fullmatch(prefix + r" (?:[1-9]|1[0-2]):[0-5][0-9](?:am|pm)", value, re.I):
            raise ValueError("Unknown advertised opening or first race time")
    return dict(row, opening=opening, first_race=race)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--venue", type=str.lower, choices=VENUES)
    parser.add_argument("--date", help="YYYY-MM-DD, read one meeting's advertised times")
    parser.add_argument("--json", action="store_true")
    url = CALENDAR
    try:
        args = parser.parse_args(argv)
        today = datetime.now(NZ).date().isoformat()
        if args.date is not None:
            try:
                if datetime.strptime(args.date, "%Y-%m-%d").date().isoformat() != args.date or args.date < today:
                    raise ValueError
            except ValueError:
                raise Invalid("Use YYYY-MM-DD for today or later (NZ)") from None
        listed = meetings(fetch(CALENDAR))
        upcoming = [r for r in listed if r["date"] >= today]
        if not upcoming:
            raise ValueError("Calendar contains only past dates")
        rows = [r for r in upcoming if (not args.venue or r["venue"] == VENUES[args.venue])
                and (not args.date or args.date == r["date"])]
        if not rows:
            raise Invalid("No matching upcoming meeting listed. Check the calendar for published dates.")
        if args.date:
            if len(rows) != 1:
                raise Invalid("More than one meeting. Narrow by venue or use the calendar links.")
            url = rows[0]["url"]
            rows = [detail(fetch(url), rows[0])]
        meta = provenance(url, OWNER, latest_data=max(r["date"] for r in rows))
        meta.update(calendar=CALENDAR, listed=len(listed), returned=len(rows), paging_complete=True,
                    partial=True, warning=NOTE, as_of=today, time_zone="Pacific/Auckland")
        result = result_envelope(rows, meta)
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        msg = str(exc) if code != 6 else f"Cannot verify race day: {exc}"
        result = error_envelope(code, msg, provenance(url, OWNER), retry_after=getattr(exc, "retry_after", None))

    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], url, file=sys.stderr)
    else:
        print(f"{OWNER} | {CALENDAR} | retrieved {meta['retrieved_at']} | {len(rows)}/{len(listed)} | Pacific/Auckland")
        print(NOTE)
        for r in rows:
            print(r["date"], r["name"], r["venue"], r["url"], sep=" | ")
            if "opening" in r:
                print(r["opening"], r["first_race"], sep=" | ")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
