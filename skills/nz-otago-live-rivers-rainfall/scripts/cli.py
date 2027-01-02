#!/usr/bin/env python3
"""Read Otago Regional Council's latest river level, flow, lake level and rainfall tables."""
import re
import sys
from datetime import datetime, timedelta, timezone

from answer import Changed, Parser, choose, fold, main as run, need, nzfetch, page, positive, skips
from dom import inside, one, read, table, text

HOST = "envdata.orc.govt.nz"
ABOUT = "https://www.orc.govt.nz/environment/water-care/water-data"
PAGES = {"levels": "https://envdata.orc.govt.nz/orcwebcontent/LatestLakeAndRiverLevels.html",
         "rain": "https://envdata.orc.govt.nz/orcwebcontent/LatestRainfallSummary.html"}
SOURCE = {
    "source_url": ABOUT,
    "publisher": "Otago Regional Council",
    "licence": "© Otago Regional Council. Personal, informational and not-for-profit use, with a prominent copyright acknowledgement: "
               "https://www.orc.govt.nz/privacy-and-tscs",
}
HEADINGS = {"levels": ["site name", "water level (m)", "flow (m^3/s)", "latest measurement time", "status"],
            "rain": ["catchment/site name", "last 1hr", "last 2hr", "last 6hr", "last 1day", "last 2days", "last 7days", "date/time"]}
RAIN = ["rain_1h_mm", "rain_2h_mm", "rain_6h_mm", "rain_1d_mm", "rain_2d_mm", "rain_7d_mm"]
PARTNERS = {"ESNZ": "Earth Sciences New Zealand", "ECAN": "Environment Canterbury", "ES": "Environment Southland"}
NZST = timezone(timedelta(hours=12), "NZST")
OLD = timedelta(hours=3)
SCOPE = {"levels": "Provisional readings that have not been checked. A water level is measured from each site's own zero point, so it is not a depth and "
                   "cannot be compared between sites. The published status compares the site with its own usual state. This is not a flood warning.",
         "rain": "Provisional rainfall totals in millimetres that have not been checked, for the periods ending at each reading time."}


def number(value):
    if value in ("-", "NA", ""):
        return None
    need(re.fullmatch(r"-?[0-9]+(\.[0-9]+)?", value), f"unreadable number {value!r}")
    return float(value)


def reading(cells, kind, now):
    values = [text(cell) for cell in cells]
    need(len(values) == len(HEADINGS[kind]), f"{len(values)} columns instead of {len(HEADINGS[kind])}")
    link = one(inside(cells[0], tag="a"), "site link").get("href").strip()
    found = re.fullmatch(r"https://envdata\.orc\.govt\.nz/AQWebPortal/Data/Location/Dashboard/[0-9]+/Location/([A-Za-z0-9_-]+)/Interval/Latest", link)
    need(found and values[0], "unexpected site link")
    when = datetime.strptime(values[3 if kind == "levels" else -1], "%Y-%m-%d %H:%M:%S").replace(tzinfo=NZST)
    need(when <= now + timedelta(minutes=10), f"reading time {when.isoformat()} is in the future")
    row = {"site": values[0], "site_id": found[1], "reading_time": when.isoformat(), "age_minutes": max(0, int((now - when).total_seconds() // 60))}
    if kind == "levels":
        level, flow = number(values[1]), number(values[2])
        need(level is not None or flow is not None, "neither a level nor a flow is given")
        row.update(water_level_m=level, flow_m3_per_s=flow, published_status=None if values[4] in ("NA", "-", "") else values[4])
    else:
        rain = [number(value) for value in values[1:7]]
        need(any(value is not None for value in rain), "no rainfall total is given")
        need(all(value is None or value >= 0 for value in rain), "a rainfall total is negative")
        row.update(zip(RAIN, rain))
    return {**row, "site_url": link}


def readings(kind, now):
    markup = nzfetch.fetch_text(PAGES[kind], allowed_hosts={HOST}, timeout=30, same_page=True)
    need(re.search(r"</table>\s*(?:</body>\s*)?(?:</html>\s*)?$", markup), "the page is incomplete")
    rows = table(one(read(markup, whole=False).find("table"), "readings table"))
    need(rows and [fold(text(cell)) for cell in rows[0]] == HEADINGS[kind], "the table headings have changed")
    good, skipped, declared, seen, catchment = [], [], {}, {}, None
    for number_, cells in enumerate(rows[1:], 1):
        if cells and all(cell is cells[0] for cell in cells) and not inside(cells[0], tag="a"):
            catchment = text(cells[0])
            size = cells[0].parent.get("grouplength")
            declared[catchment] = int(size) if size.isdigit() else None
            seen[catchment] = 0
            continue
        name = text(cells[0]) if cells else ""
        try:
            need(catchment, "the row stands before any catchment heading")
            seen[catchment] += 1
            good.append({"catchment": catchment, **reading(cells, kind, now)})
        except ValueError as exc:
            skipped.append({"record": name or f"row {number_}", "reason": str(exc)})
    for name, size in declared.items():
        if size is not None and size != seen[name]:
            skipped.append({"record": f"{name} catchment", "reason": f"the source says it has {size} sites but {seen[name]} are listed"})
    if not good:
        raise Changed(f"no reading could be read{', first: ' + skipped[0]['reason'] if skipped else ''}")
    return good, skipped


def partner(row):
    code = re.search(r"\(([A-Za-z]+)\)\s*$", row["site"])
    return PARTNERS.get(code[1].upper(), code[1]) if code else None


def work(args):
    now = datetime.now(NZST)
    rows, skipped = readings(args.command, now)
    newest = max(row["reading_time"] for row in rows)
    meta = {"source_url": PAGES[args.command], "latest_data": newest, "timezone": "NZST (UTC+12) all year. Add one hour for daylight time.",
            "scope": SCOPE[args.command], "sites_in_table": len(rows), **skips(skipped), "notes": []}
    if now - datetime.fromisoformat(newest) > OLD:
        meta["notes"].append(f"The whole table is out of date. Its newest reading is from {newest}.")
    if args.catchment:
        names = choose(args.catchment, [row["catchment"] for row in rows], "Catchment")
        rows = [row for row in rows if row["catchment"] in names]
    if args.site:
        names = choose(args.site, [row["site"] for row in rows], "Site")
        rows = [row for row in rows if row["site"] in names]
    others = [row for row in rows if partner(row)]
    rows = [row for row in rows if not partner(row)]
    meta["partner_sites_not_returned"] = [{"site": row["site"], "owner": partner(row), "site_url": row["site_url"]} for row in others]
    if others:
        meta["notes"].append(f"{len(others)} matching site(s) belong to another organisation, so their readings are not returned: "
                             f"{'; '.join(row['site'] for row in others)}. Read them on the council's page.")
    old = [row["site"] for row in rows if row["age_minutes"] > OLD.total_seconds() / 60]
    if old:
        meta["notes"].append(f"{len(old)} site(s) have a reading over 3 hours old: {'; '.join(old)}.")
    shown, counts = page(rows, args.limit)
    return shown, {**meta, **counts}


def line(row):
    if "rain_1h_mm" in row:
        totals = [f"{label} {'no total' if row[key] is None else format(row[key], 'g') + ' mm'}"
                  for label, key in zip(("1 h", "2 h", "6 h", "1 day", "2 days", "7 days"), RAIN)]
        return f"{row['site']} ({row['catchment']}): {', '.join(totals)}, to {row['reading_time']}"
    level = "no level" if row["water_level_m"] is None else f"level {row['water_level_m']:g} m"
    flow = "no flow" if row["flow_m3_per_s"] is None else f"flow {row['flow_m3_per_s']:g} m³/s"
    return f"{row['site']} ({row['catchment']}): {level}, {flow}, {row['published_status'] or 'no status'}, at {row['reading_time']}"


def parser():
    top = Parser(description=__doc__)
    sub = top.add_subparsers(dest="command", required=True)
    for name, about in (("levels", "latest river and lake levels and river flows"), ("rain", "latest rainfall totals")):
        command = sub.add_parser(name, help=about)
        command.add_argument("--site", help="site name or part of one, such as Pomahaka")
        command.add_argument("--catchment", help="Upper Clutha, Kawarau, Manuherekia, North Otago, Taieri, Dunedin, Lower Clutha or South Otago")
        command.add_argument("--limit", type=positive, default=100, help="most sites to return (default 100)")
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return top


def main(argv):
    return run(argv, parser(), work, line, SOURCE)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
