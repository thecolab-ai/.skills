#!/usr/bin/env python3
"""Read Marlborough Lines' list of upcoming planned power outages."""
import re
from datetime import date, datetime, time, timedelta

from source import Changed, Invalid, Parser, fetch, iso_date, note_skipped, nztime, plain, run

import empty_page  # lib/, put on the path by source.py

HOSTS = ("www.marlboroughlines.co.nz",)
URL = "https://www.marlboroughlines.co.nz/upcoming-planned-outages"
PUBLISHER = "Marlborough Lines Limited"
COLUMNS = ["date", "area", "streets/bays affected", "time", "customers affected", "reference", "reason"]
MONTHS = ("january february march april may june july august september october november december").split()
DAYS = "monday tuesday wednesday thursday friday saturday sunday".split()
DAY = re.compile(r"([a-z]+),? (\d{1,2})(?:st|nd|rd|th)? ([a-z]+)(?: (\d{4}))?")
CLOCK = r"(\d{1,2})(?:[:.](\d{2}))? ?(am|pm)"
HOURS = re.compile(CLOCK + r" (?:to )?" + CLOCK)
SHORT = {"rd": "road", "st": "street", "dr": "drive", "ave": "avenue", "pl": "place", "ln": "lane", "cres": "crescent",
         "tce": "terrace", "sh": "state highway", "sh1": "state highway 1", "sh6": "state highway 6",
         "sh63": "state highway 63", "hwy": "highway", "mt": "mount"}
PAST_DAYS, AHEAD_DAYS = 60, 200  # a printed date further off than this is a misprint, not a notice


def today():
    return nztime.now().date()


def which_date(text, now):
    """The page prints a weekday, day and month without a year. Only one nearby year fits all three."""
    parts = DAY.fullmatch(plain(text))
    if not parts or parts[1] not in DAYS or parts[3] not in MONTHS:
        raise ValueError(f"unreadable date {text!r}")
    for year in [int(parts[4])] if parts[4] else (now.year - 1, now.year, now.year + 1):
        try:
            day = date(year, MONTHS.index(parts[3]) + 1, int(parts[2]))
        except ValueError:
            continue
        if day.weekday() == DAYS.index(parts[1]) and -PAST_DAYS <= (day - now).days <= AHEAD_DAYS:
            return day
    raise ValueError(f"the weekday and date {text!r} do not match a day near today")


def clock(hour, minute, half):
    hour, minute = int(hour), int(minute or 0)
    if not 1 <= hour <= 12 or minute > 59:
        raise ValueError("not a time")
    return time(hour % 12 + (12 if half == "pm" else 0), minute)


def window(text, day):
    """Start and end with the New Zealand offset, or (None, None) when the words are not one plain period."""
    parts = HOURS.fullmatch(plain(text))
    if not parts:
        return None, None
    try:
        start, end = clock(*parts.groups()[:3]), clock(*parts.groups()[3:])
    except ValueError:
        return None, None
    last = day
    if end <= start:
        if (parts[3], parts[6]) != ("pm", "am"):
            return None, None
        last = day + timedelta(days=1)
    return tuple(datetime.combine(d, t, nztime.NZ).isoformat() for d, t in ((day, start), (last, end)))


def read(cells, now):
    if len(cells) != len(COLUMNS):
        raise ValueError(f"{len(cells)} cells instead of {len(COLUMNS)}")
    when, area, streets, hours, customers, reference, reason = cells
    if not (area or streets) or not hours:
        raise ValueError("no place or no time")
    day = which_date(when, now)
    start, end = window(hours, day)
    count = customers.replace(",", "")
    return {"date": day.isoformat(), "date_printed": when, "area": area or None, "streets": streets or None,
            "start": start, "end": end, "time_printed": hours,
            "customers_affected": int(count) if re.fullmatch(r"\d+", count) else None,
            "customers_printed": customers or None, "reference": reference or None, "reason": reason or None}


def outages(markup, now):
    """(records, skipped). A finished table with its headings and only blank rows lists no outages."""
    empty_page.whole_list(markup)
    page = empty_page.read(markup)
    tables = []
    for table in page.find("table"):
        if not page.displayed(table):
            continue
        lines = [[" ".join(page.lines(c)) for c in row.children if getattr(c, "tag", "") in ("td", "th")]
                 for row in table.walk() if row.tag == "tr"]
        if lines and [plain(c).rstrip(": ") for c in lines[0]] == [plain(c) for c in COLUMNS]:
            tables.append((table, lines[1:]))
    if len(tables) != 1:
        raise Changed(f"expected one planned outage table with the usual headings, found {len(tables)}")
    table, lines = tables[0]
    if any(table in node.up() or node in table.up() for node in page.where):
        raise Changed("the outage table is damaged")
    good, skipped = [], []
    for number, cells in enumerate(lines, 1):
        if not any(cells):
            continue
        try:
            good.append(read(cells, now))
        except ValueError as exc:
            skipped.append(f"row {number} ({' | '.join(c for c in cells if c)[:200]}): {exc}")
    if skipped and not good:
        raise Changed(f"no readable outage in the table ({skipped[0]})")
    if not good:
        empty_page.no_failure(markup)  # an empty table beside a fault message proves nothing
    return good, skipped


def words(text):
    text = re.sub(r"[^\w ]", " ", plain(text))
    return " " + " ".join(SHORT.get(w, w) for w in text.split()) + " "


def answer(args):
    now = today()
    start = args.start or now
    if args.end and start > args.end:
        raise Invalid("--to is before the first day asked for" + ("" if args.start else ", which is today"))
    wanted = [words(t) for t in args.match or []]
    if any(not w.strip() for w in wanted):
        raise Invalid("--match needs a street, bay or area name")
    held, skipped = outages(fetch(URL, HOSTS), now)
    held.sort(key=lambda r: (r["date"], r["start"] or ""))
    # An overnight outage counts on the day it ends too, so it stays listed until it is over.
    found = [r for r in held if start.isoformat() <= (r["end"] or r["date"])[:10]
             and r["date"] <= (args.end or date.max).isoformat()
             and (not wanted or any(w in words(r["area"]) or w in words(r["streets"]) for w in wanted))]
    meta = {"timezone": "Pacific/Auckland", "total": len(found), "outages_on_page": len(held), "areas_on_page": sorted({r["area"] for r in held if r["area"]}),
            "first_day_asked": start.isoformat(), "last_day_asked": args.end.isoformat() if args.end else None,
            "latest_data": held[-1]["date"] if held else None, "notes": [
                "The page prints no year. It is worked out from the printed weekday. The page does not say when it was updated."]}
    note_skipped(meta, skipped)
    if held and max((r["end"] or r["date"])[:10] for r in held) < now.isoformat():
        meta["notes"].append("STALE: every outage on the page is in the past, so the list may not have been updated.")
    if not held:
        meta["notes"].append("Marlborough Lines published its table with no outages in it.")
    elif not found:
        meta["notes"].append("No listed outage matches. The list names streets and bays, not every address, so this does "
                             "not prove that the power will stay on. Areas listed: " + ", ".join(meta["areas_on_page"]) + ".")
    if any(r["start"] is None for r in found):
        meta["notes"].append("At least one time could not be read as a single period. Use time_printed.")
    return found, meta


def show(args, found, meta):
    if not found:
        print("No planned outages matched." if meta["outages_on_page"] else "No planned outages are listed.")
    for r in found:
        day = date.fromisoformat(r["date"])
        print(f"{DAYS[day.weekday()].title()} {r['date']}, {r['time_printed']} NZ time: {r['area'] or 'area not given'}")
        print(f"  {r['streets'] or 'streets not given'}")
        print(f"  Customers: {r['customers_printed'] or 'not given'}. Reason: {r['reason'] or 'not given'}. "
              f"Reference: {r['reference'] or 'not given'}")


def build():
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("planned", help="planned outages from today on")
    one.add_argument("--match", action="append", help="street, bay or area name. Repeat it for either of several names")
    one.add_argument("--from", dest="start", type=iso_date, help="first New Zealand date, YYYY-MM-DD (default today)")
    one.add_argument("--to", dest="end", type=iso_date, help="last New Zealand date, YYYY-MM-DD")
    one.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    return parser


def main(argv=None):
    return run(argv, build(), answer, show, URL, PUBLISHER, None)


if __name__ == "__main__":
    raise SystemExit(main())
