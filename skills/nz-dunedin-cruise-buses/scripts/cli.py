#!/usr/bin/env python3
"""List the extra Route 14 buses planned between Port Chalmers and Dunedin on cruise ship days."""
import re
import sys
from datetime import date, datetime
from urllib.parse import urljoin

from answer import Invalid, Parser, choose, day, fold, main as run, need, nzfetch, page, positive, skips
from dom import read, table, text
from nztime import NZ

HOST = "www.orc.govt.nz"
INDEX = "https://www.orc.govt.nz/orbus/travel-with-us/using-the-bus/cruise-ships"
SOURCE = {
    "source_url": INDEX,
    "publisher": "Otago Regional Council (Orbus)",
    "licence": "© Otago Regional Council. Personal, informational and not-for-profit use, with a prominent copyright acknowledgement: "
               "https://www.orc.govt.nz/privacy-and-tscs",
}
HEADINGS = ["date", "vessel", "route 14 – port chalmers to city", "route 14 – city to port chalmers"]
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")
MONTH_PAGE = re.compile(r"/cruise-ships/([a-z]+)-(20\d\d)-route-14-extra-buses/?")
CLOCK = re.compile(r"(1[0-2]|[1-9]):([0-5]\d)\s*([AP])\.?M\.?", re.I)
NO_EXTRA = "no extra buses needed for this visit"
CHANGE = ("These are planned trips. The council says that extra buses may be changed or cancelled when a ship is late, and do not run when a ship cancels. "
          "It asks people to check the Orbus Facebook page or call 0800 672 8736.")


def fetch(url):
    return nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=30, same_page=True)


def published():
    """The months that have a table, as {(year, month): address}."""
    found = {}
    for link in read(fetch(INDEX), title="Cruise ships").find("a"):
        address = urljoin(INDEX, link.get("href") or "").split("#")[0]
        month = MONTH_PAGE.search(address)
        if month and address.startswith(INDEX) and month[1].capitalize() in MONTHS:
            found[int(month[2]), MONTHS.index(month[1].capitalize()) + 1] = address.rstrip("/")
    need(found, "the page links to no monthly bus tables")
    return dict(sorted(found.items()))


def times(cell):
    """Departure times as HH:MM, or an empty list when the council says no extra buses are needed."""
    said = text(cell)
    if fold(said) == NO_EXTRA:
        return []
    found = [f"{int(hour) % 12 + (12 if half.upper() == 'P' else 0):02d}:{minute}" for hour, minute, half in CLOCK.findall(said)]
    if not found or re.sub(r"[\s,;]+", "", CLOCK.sub("", said)):
        raise ValueError(f"unreadable departure times {said!r}")
    return found


def month_days(markup, year, month, url):
    """One record per published schedule. Ships that share one table cell share one set of buses."""
    found = read(markup, title="Route 14")
    grids = [grid for grid in (table(node) for node in found.find("table")) if grid and [fold(text(cell)) for cell in grid[0]] == HEADINGS]
    need(len(grids) == 1 and len(grids[0]) > 1, f"the {MONTHS[month - 1]} {year} table is missing or its headings have changed")
    stamps = {text(node) for node in found.find("strong") if node.parent is not None and fold(text(node.parent)).startswith("page last updated")}
    updated = datetime.strptime(stamps.pop(), "%d %B %Y").date().isoformat() if len(stamps) == 1 else None
    rows, skipped, shared = [], [], {}
    for cells in grids[0][1:]:
        said = [text(cell) for cell in cells]
        if not any(said):
            continue
        try:
            if len(cells) != 4 or not said[1]:
                raise ValueError("the row does not have a date, a ship and two directions")
            when = datetime.strptime(said[0], "%d %b %y").date()
            if (when.year, when.month) != (year, month):
                raise ValueError(f"the date is not in {MONTHS[month - 1]} {year}")
            out, back = times(cells[2]), times(cells[3])
        except ValueError as exc:
            skipped.append({"record": " | ".join(said[:2]), "reason": str(exc), "page_url": url})
            continue
        ship = {"name": said[1].rstrip("* "), "expected_busiest_day": "*" in said[1]}
        key = (when, id(cells[2]), id(cells[3]))
        if out + back and key in shared:
            shared[key]["ships"].append(ship)
            continue
        shared[key] = {"date": when.isoformat(), "ships": [ship], "extra_buses": bool(out or back), "port_chalmers_to_city": out, "city_to_port_chalmers": back,
                       "page_updated": updated, "page_url": url}
        rows.append(shared[key])
    need(rows, f"the {MONTHS[month - 1]} {year} table has no ship visit that can be read" + (f", first: {skipped[0]['reason']}" if skipped else ""))
    return rows, skipped


def label(key):
    return f"{MONTHS[key[1] - 1]} {key[0]}"


def work(args):
    pages = published()
    if args.command == "months":
        return [{"month": f"{year}-{month:02d}", "page_url": url} for (year, month), url in pages.items()], {}
    first = args.date or args.start or datetime.now(NZ).date()
    end = args.date or args.end
    if args.date and args.end:
        raise Invalid("--to goes with --from, not --date")
    if end and first > end:
        raise Invalid("--from is after --to")
    listed = "; ".join(map(label, pages))
    wanted = [key for key in pages if key >= (first.year, first.month) and (end is None or key <= (end.year, end.month))]
    if not wanted:
        raise Invalid(f"No extra bus table is published for that period. Published months: {listed}.")
    rows, skipped, last = [], [], None
    for key in wanted:
        try:
            got, bad = month_days(fetch(pages[key]), *key, pages[key])
            rows, skipped = rows + got, skipped + bad
        except (nzfetch.FetchError, ValueError) as exc:
            last = exc
            skipped.append({"record": f"{label(key)} table", "reason": f"{type(exc).__name__}: {exc}", "page_url": pages[key]})
    if last is not None and not rows:
        raise last
    notes = [CHANGE]
    read_ = rows
    rows = [row for row in rows if row["date"] >= first.isoformat() and (end is None or row["date"] <= end.isoformat())]
    if args.ship:
        ships = [ship["name"] for row in read_ for ship in row["ships"]]
        try:
            names = choose(args.ship, ships, "Ship")
        except Invalid:
            if last is not None:
                raise last
            months = sorted({tuple(map(int, row["date"].split("-")[:2])) for row in read_})
            raise Invalid(f"No ship called {args.ship!r} is in the tables read ({'; '.join(map(label, months))}). They have: {'; '.join(sorted(set(ships)))}. "
                          "Other months are not checked.") from None
        others = sorted({ship["name"] for row in rows for ship in row["ships"]})
        rows = [row for row in rows if any(ship["name"] in names for ship in row["ships"])]
        if not rows:
            listed_on = sorted({row["date"] for row in read_ if any(ship["name"] in names for ship in row["ships"])})
            notes.append(f"{'; '.join(names)} is not listed in that period. The tables read list it on: {', '.join(listed_on)}."
                         + (f" Ships listed in that period: {'; '.join(others)}." if others else ""))
    if args.extra_only:
        rows = [row for row in rows if row["extra_buses"]]
    if not rows and last is not None:
        raise last
    missing = []
    if end:
        step = (first.year, first.month)
        while step <= (end.year, end.month):
            if step not in pages:
                missing.append(label(step))
            step = (step[0] + step[1] // 12, step[1] % 12 + 1)
    if missing:
        notes.append(f"No table is published for {'; '.join(missing[:12])}{' and later months' if len(missing) > 12 else ''}.")
    if not rows:
        notes.append(f"The published tables ({listed}) list no such ship visit in that period"
                     + (", but some entries could not be read, so this may be wrong." if skipped else ".") + " The normal Route 14 timetable is not covered here.")
    if any(row["expected_busiest_day"] for one in rows for row in one["ships"]):
        notes.append("expected_busiest_day marks the days the council expects to be busiest.")
    shown, counts = page(sorted(rows, key=lambda row: row["date"]), args.limit)
    updated = [row["page_updated"] for row in shown if row["page_updated"]]
    source = {"source_url": shown[0]["page_url"]} if len({row["page_url"] for row in shown}) == 1 else {}
    return shown, {**source, "latest_data": max(updated) if updated else None, "time_zone": "New Zealand time (Pacific/Auckland)", "published_months": listed,
                   "months_not_published": missing, **counts, **skips(skipped), "notes": notes}


def line(row):
    if "month" in row:
        return f"{row['month']}  {row['page_url']}"
    ships = ", ".join(ship["name"] + (" (expected busiest day)" if ship["expected_busiest_day"] else "") for ship in row["ships"])
    when = date.fromisoformat(row["date"])
    if not row["extra_buses"]:
        return f"{when:%a} {when.day} {when:%b %Y}  {ships}: no extra buses needed for this visit"
    return "\n".join([f"{when:%a} {when.day} {when:%b %Y}  {ships}", f"  Port Chalmers to city: {', '.join(row['port_chalmers_to_city']) or 'none'}",
                      f"  City to Port Chalmers: {', '.join(row['city_to_port_chalmers']) or 'none'}"])


def parser():
    top = Parser(description=__doc__)
    sub = top.add_subparsers(dest="command", required=True)
    days = sub.add_parser("days", help="ship days from today on, with the extra bus times")
    when = days.add_mutually_exclusive_group()
    when.add_argument("--date", type=day, help="one day, YYYY-MM-DD")
    when.add_argument("--from", dest="start", type=day, help="first day, YYYY-MM-DD (default today)")
    days.add_argument("--to", dest="end", type=day, help="last day, YYYY-MM-DD (default the end of the published tables)")
    days.add_argument("--ship", help="part of a ship name")
    days.add_argument("--extra-only", action="store_true", help="only days with extra buses")
    days.add_argument("--limit", type=positive, default=60, help="most ship visits to show (default 60)")
    months = sub.add_parser("months", help="months that have a published table")
    for command in (days, months):
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return top


def main(argv):
    return run(argv, parser(), work, line, SOURCE)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
