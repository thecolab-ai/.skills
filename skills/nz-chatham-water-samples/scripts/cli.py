#!/usr/bin/env python3
"""Laboratory and field results from the Chatham Islands stream, lake and lagoon monitoring sites."""
# Every answer has source_url, publisher, licence, retrieved_at and latest_data.
from __future__ import annotations

import csv
from datetime import date, datetime, timedelta, timezone
import io
import re
import sys
import unicodedata

import dom
import source
import empty_page
from source import InputError, SourceError, finish

from nztime import NZ  # noqa: E402  (source.py puts lib on the path)

COUNCIL = "https://www.cic.govt.nz/services/environmental-data/water-quality-data"
EXPORT = "https://www.ecan.govt.nz/data/water-quality-data/exportallsample/"
HOSTS = ("www.cic.govt.nz", "www.ecan.govt.nz")
PUBLISHER = "Environment Canterbury, for Chatham Islands Council"
LICENCE = "CC BY 4.0"
TERMS = "https://www.ecan.govt.nz/document/download?uri=3957205"
HEADINGS = ["Site ID", "SampleID", "Collection Date", "Measurement", "Value", "Units"]
MOST_SITES = 4
STALE_DAYS = 200  # samples are quarterly and can take three months to appear
FIRST = "2005-01-01"
PROVISIONAL = "Results are provisional: not yet checked by Environment Canterbury, and they can change. Sample times have no stated time zone."


def today():
    return (datetime.now(timezone.utc).astimezone(NZ) + timedelta(minutes=45)).date()


def words(text):
    text = unicodedata.normalize("NFKD", str(text)).casefold().replace("air base", "airbase")
    text = "".join(c for c in text if not unicodedata.combining(c)).replace("'", "").replace("’", "")
    return [w for w in re.findall(r"[a-z0-9]+", text) if w not in ("at", "the", "road", "rd")]


def load_sites():
    """The council's own list of monitored sites. ECan's wider catalogue has old and private sampling places."""
    page = source.fetch(COUNCIL, HOSTS, 3_000_000, json_reply=False).decode("utf-8", "replace")
    empty_page.whole_list(page)
    sites = {}
    for table in dom.parse(page).all("table"):
        caption = table.one("caption")
        count = caption and re.search(r"(\d+) sites we monitor", caption.text(), re.I)
        if not count:
            continue
        for row in table.all("tr"):
            cells = [c.text() for c in row.walk() if c.tag in ("td", "th")]
            if len(cells) == 2 and re.fullmatch(r"SQ\d{5}", cells[1].strip()) and cells[0].strip():
                sites[cells[1].strip()] = " ".join(cells[0].split())
        if len(sites) != int(count[1]):
            raise SourceError("the monitored site count does not match the council table")
    if not sites:
        raise SourceError("the council page no longer lists site IDs")
    return sites


def pick_sites(wanted, sites):
    if re.fullmatch(r"SQ\d+", wanted.strip(), re.I):
        found = [s for s in sites if s == wanted.strip().upper()]
    else:
        asked = words(wanted)
        found = [s for s, name in sites.items() if words(name) == asked] or \
                [s for s, name in sites.items() if asked and set(asked) <= set(words(name))]
    listed = "; ".join(f"{name} ({s})" for s, name in sites.items() if not found or s in found)
    if not found:
        raise InputError(f"no monitored site matches {wanted!r}. The council lists: {listed}")
    if len(found) > MOST_SITES:
        raise InputError(f"{wanted!r} matches {len(found)} sites. Choose one: {listed}")
    return found


def read_time(text):
    """('2026-09-14', '15:10') from '14-Sep 2026 15:10pm'. The hour is already in 24-hour form, and 00:00 stands for no time."""
    m = re.fullmatch(r"(\d{1,2})-([A-Z][a-z]{2}) (\d{4})(?: (\d{1,2}):(\d\d)(?:am|pm)?)?", text.strip())
    if not m:
        return None, None
    try:
        day = datetime.strptime(f"{m[1]} {m[2]} {m[3]}", "%d %b %Y").date()
        clock = f"{int(m[4]):02}:{m[5]}" if m[4] and int(m[4]) < 24 and int(m[5]) < 60 else None
    except ValueError:
        return None, None
    if day > today():
        return None, None
    return day.isoformat(), None if clock == "00:00" else clock


def read_value(text):
    """The printed value, its number when it is an exact one, and < or > when it is only a limit."""
    m = re.fullmatch(r"([<>]?)\s*(-?\d+(?:\.\d+)?)", text.strip())
    if not m:
        return None
    return {"value": text.strip(), "number": None if m[1] else float(m[2]), "qualifier": m[1] or None}


def load_results(site, name):
    raw = source.fetch(EXPORT + site, HOSTS, 8_000_000, json_reply=False)
    try:
        rows = list(csv.reader(io.StringIO(raw.decode("utf-8-sig"))))
    except (UnicodeDecodeError, csv.Error) as exc:
        raise SourceError(f"the export for {site} is not a readable CSV file ({exc})") from exc
    if len(rows) < 3 or rows[0] != ["Site ID", site] or rows[2] != HEADINGS:
        raise SourceError(f"the export for {site} no longer has the headings {', '.join(HEADINGS)}")
    results, skipped = [], []
    for number, row in enumerate(rows[3:], 4):
        if not any(c.strip() for c in row):
            continue
        day, clock = read_time(row[2]) if len(row) == 6 else (None, None)
        value = read_value(row[4]) if len(row) == 6 else None
        if day is None or value is None or row[0] != site or not row[3].strip():
            skipped.append((day, f"{site} line {number}: {', '.join(row[1:5])[:90]}"))
            continue
        results.append({"site_id": site, "site": name, "sample_id": row[1].strip(), "sample_date": day, "sample_time": clock,
                        "measurement": " ".join(row[3].split()), **value, "unit": " ".join(row[5].split()) or None})
    if not results:
        raise SourceError(f"the export for {site} has no readable results")
    return results, skipped


def pick_measures(wanted, names):
    asked = words(wanted)
    joined = "".join(asked)
    found = [n for n in names if words(n) == asked or "".join(words(n)) == joined] or \
            [n for n in names if asked and set(asked) <= set(words(n))]
    return found


def collect(args, meta):
    sites = load_sites()
    chosen = pick_sites(args.site, sites)
    everything, skipped, warnings = {}, {}, [PROVISIONAL, f"Water quality data terms: {TERMS}"]
    for site in chosen:
        everything[site], skipped[site] = load_results(site, sites[site])
    if len(chosen) > 1:
        warnings.append(f"{args.site!r} matches {len(chosen)} sites: " + "; ".join(f"{sites[s]} ({s})" for s in chosen))
    names = sorted({r["measurement"] for rows in everything.values() for r in rows})
    if args.measure:
        measures = pick_measures(args.measure, names)
        if not measures:
            raise InputError(f"no measurement matches {args.measure!r}. These sites have: " + "; ".join(names))
        close = [n for n in names if n not in measures and set(words(args.measure)) <= set(words(n))]
        if close:
            warnings.append("Also measured under other names: " + "; ".join(close))
        everything = {s: [r for r in rows if r["measurement"] in measures] for s, rows in everything.items()}
        warnings += [f"{sites[s]} ({s}) has no results for {args.measure!r}." for s, rows in everything.items() if not rows]
    newest = {s: max(r["sample_date"] for r in rows) for s, rows in everything.items() if rows}
    limit = (today() - timedelta(days=STALE_DAYS)).isoformat()
    warnings += [f"OLD: the newest result for {sites[s]} ({s}) is from {day}." for s, day in newest.items() if day < limit]
    meta["latest_data"] = max(newest.values())
    meta["source_url"], meta["source_urls"] = EXPORT + chosen[0], [EXPORT + s for s in chosen]
    meta["site_list_url"], meta["terms_url"] = COUNCIL, TERMS
    return everything, skipped, newest, warnings


def bad_rows(skipped, since):
    """Unreadable rows from the dates asked for, and all with no readable date."""
    return [text for rows in skipped.values() for day, text in rows if day is None or day >= since]


def do_sites(args, meta):
    meta["source_url"] = COUNCIL
    return finish(meta, [{"site_id": s, "site": name, "results_csv": EXPORT + s} for s, name in load_sites().items()])


def do_latest(args, meta):
    everything, skipped, newest, warnings = collect(args, meta)
    results, older, start = [], [], "9999"
    for site, rows in everything.items():
        if not rows:
            continue
        since = "" if args.measure else (date.fromisoformat(newest[site]) - timedelta(days=365)).isoformat()
        start = min(start, since)
        last = {}
        for r in rows:
            last[r["measurement"]] = max(last.get(r["measurement"], ("", "")), (r["sample_date"], r["sample_time"] or ""))
        for r in sorted(rows, key=lambda r: (r["measurement"].casefold(), r["sample_id"])):
            if (r["sample_date"], r["sample_time"] or "") == last[r["measurement"]]:
                if r["sample_date"] >= since:
                    results.append(r)
                else:
                    older.append({"site_id": site, "measurement": r["measurement"], "last_measured": r["sample_date"]})
    if len({(r["site_id"], r["sample_id"]) for r in results}) > len(newest):
        warnings.append("Results come from more than one sample. Give the date with each value.")
    if older:
        meta["not_measured_in_last_year"] = older
    return finish(meta, results, bad_rows(skipped, start), warnings)


def do_history(args, meta):
    everything, skipped, newest, warnings = collect(args, meta)
    end = args.to or max(newest.values())
    if args.to is None and args.since and args.since > end:
        end = today().isoformat()
    start = args.since
    if start is None:
        start = (date.fromisoformat(end) - timedelta(days=3 * 365)).isoformat()
        first = min(r["sample_date"] for rows in everything.values() for r in rows)
        if first < start:
            warnings.append(f"Shows three years. Use --from for older results, back to {first}.")
    if start > end:
        raise InputError(f"the first date {start} is after the last date {end}")
    results = [r for rows in everything.values() for r in rows if start <= r["sample_date"] <= end]
    results.sort(key=lambda r: (r["site_id"], r["measurement"], r["sample_date"], r["sample_time"] or ""))
    meta.update({"from": start, "to": end, "total": sum(map(len, everything.values()))})
    return finish(meta, results, bad_rows(skipped, start), warnings)


def day_option(value):
    if not re.fullmatch(r"\d{4}-\d\d-\d\d", value):
        raise ValueError(value)
    found = date.fromisoformat(value).isoformat()
    if not FIRST <= found <= today().isoformat():
        raise ValueError(value)
    return found


day_option.__name__ = "past date (YYYY-MM-DD, 2005 or later)"


def build_parser():
    parser = source.Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True, parser_class=source.Parser)
    sites = sub.add_parser("sites", help="the monitored sites and their IDs")
    latest = sub.add_parser("latest", help="newest result of each measurement at a site")
    history = sub.add_parser("history", help="results of one measurement over time")
    for command in (latest, history):
        command.add_argument("site", help="site name, words from it, or an ID such as SQ34861")
    latest.add_argument("--measure", help="one measurement, such as 'E. coli'")
    history.add_argument("--measure", required=True, help="measurement, such as 'E. coli' or 'Total Nitrogen'")
    history.add_argument("--from", dest="since", type=day_option, help="first date, YYYY-MM-DD (default: three years)")
    history.add_argument("--to", type=day_option, help="last date, YYYY-MM-DD")
    for command in (sites, latest, history):
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    return parser


HANDLERS = {"sites": do_sites, "latest": do_latest, "history": do_history}


def lookup(argv):
    return source.lookup(build_parser(), HANDLERS, argv, "https://www.ecan.govt.nz/data/water-quality-data/", PUBLISHER, LICENCE)


def line(r):
    if "measurement" not in r:
        return f"{r['site_id']}  {r['site']}"
    unit = f" {r['unit']}" if r["unit"] else ""
    when = f"{r['sample_date']} {r['sample_time'] or ''}".strip()
    return f"{when}  {r['site']} ({r['site_id']}): {r['measurement']} {r['value']}{unit} [sample {r['sample_id']}]"


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    return source.show(lookup(argv), argv, line)


if __name__ == "__main__":
    raise SystemExit(main())
