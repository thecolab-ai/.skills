#!/usr/bin/env python3
"""Read Brisbane Airtrain's regular hours or posted service changes."""
import argparse
import html
import json
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URLS = {
    "hours": "https://www.airtrain.com.au/travel-info/frequency-and-hours/",
    "changes": "https://www.airtrain.com.au/travel-info/service-changes/",
}
PUBLISHER = "Airtrain Citylink Limited"
LICENCE = "Copyright Airtrain Citylink Limited"
SCOPE = {
    "hours": "Regular departures only. Applicability on a particular date is unknown. Check service changes.",
    "changes": "Posted Airtrain line notices only. Active status unknown. Images and linked pages are excluded.",
}
PERIODS = {"WEEKDAYS", "WEEKENDS / PUBLIC HOLIDAYS"}
ROUTES = {"Airport – Gold Coast", "Gold Coast – Airport", "Central – Airport"}
COLUMNS = ["Route", "First Departure", "Last Departure", "Peak Intervals", "Off-Peak Intervals"]


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", value)).split())


def tables(fragment):
    found = re.findall(r"<table\b[^>]*>(.*?)</table>", fragment, re.S)
    if len(found) != fragment.count("<table") or len(found) != fragment.count("</table>"):
        raise ValueError("Incomplete Airtrain table")
    return found


def rows(table):
    raw = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    if text(re.sub(r"<tr\b[^>]*>.*?</tr>", "", table, flags=re.S)):
        raise ValueError("Unexpected content outside rows")
    if len(raw) != table.count("<tr") or len(raw) != table.count("</tr>"):
        raise ValueError("Incomplete table row")
    result = []
    for row in raw:
        cells = re.findall(r"<(td|th)\b[^>]*>(.*?)</\1>", row, re.S)
        if not cells or len(cells) != len(re.findall(r"<t[dh]\b", row)):
            # A broken row is local when its enclosing tr is still intact.
            result.append([])
            continue
        result.append([value for _, value in cells])
    return result


def hours(page, skipped):
    records = []
    periods = []
    routes = {plain(route): route for route in ROUTES}
    for table in tables(page):
        grid = [[text(cell) for cell in row] for row in rows(table)]
        if (len(grid) < 2 or len(grid[0]) != 1
                or list(map(plain, grid[1])) != list(map(plain, COLUMNS))):
            raise ValueError("Regular hours table changed")
        period = grid[0][0]
        periods.append(period)
        seen = set()
        for index, row in enumerate(grid[2:], 1):
            route = row[0] if row and row[0] else f"row {index}"
            key = plain(route)
            if (len(row) != 5 or key not in routes or key in seen
                    or not all(re.fullmatch(r"(?:0?[1-9]|1[0-2]):[0-5]\d[ap]m", t) for t in row[1:3])
                    or not all(re.fullmatch(r"[1-9]\d* mins|[-‐‑‒–—―−]", t, re.I) for t in row[3:])):
                skipped.append(f"{period} {route}")
                continue
            seen.add(key)
            _, first, last, peak, off_peak = row
            records.append(dict(period=period, route=route, first_departure=first,
                                last_departure=last, peak_interval=peak, off_peak_interval=off_peak))
        if grid[2:] and not seen:
            raise ValueError("No readable routes for " + period)
        labels = {plain(row[0]) for row in grid[2:] if row}
        if seen and len(labels) < len(ROUTES):
            for key in sorted(routes.keys() - labels):
                skipped.append(f"{period} {routes[key]} (missing)")
    if not records or sorted(periods) != sorted(PERIODS):
        raise ValueError("Missing or unexpected periods")
    return records


def links(fragment):
    return [dict(label=text(label), url=html.unescape(url)) for url, label in
            re.findall(r'<a\b[^>]*href="(https://[^"]+)"[^>]*>(.*?)</a>', fragment, re.S)]


def changes(page, skipped):
    records = []
    marker = '<div class="service-change-item">'
    blocks = page.split(marker)[1:]
    if (len(blocks) < page.count('class="service-change-item-content"')
            or len(blocks) < page.count('class="service-change-item-title"')):
        raise ValueError("Service change coverage unknown")
    table_count = 0
    for index, block in enumerate(blocks, 1):
        title = re.search(r'<div class="service-change-item-title">(.*?)</div>', block, re.S)
        body = re.search(r'<div class="service-change-item-left">(.*?)</div>', block, re.S)
        if (not title or not body or not text(title[1]) or "<div" in body[1]
                or block.count('class="service-change-item-left"') != 1
                or block.count('class="service-change-item-title"') != 1
                or block.count('class="service-change-item-content"') != 1):
            table_count += len(tables(block))
            skipped.append(text(title[1]) if title and text(title[1]) else f"notice {index}")
            continue
        content = body[1]
        impacts = []
        for table in tables(content):
            table_count += 1
            grid = rows(table)
            if impacts or len(grid) < 2 or list(map(text, grid[0])) != ["Dates", "Travel changes"]:
                raise ValueError("Unexpected service change table")
            for pos, row in enumerate(grid[1:], 1):
                if len(row) != 2 or not all(map(text, row)):
                    label = (text(row[0]) if row else "") or f"impact {pos}"
                    skipped.append(f"{text(title[1])} {label}")
                    continue
                dates, impact = row
                impacts.append(dict(dates=text(dates), travel_changes=text(impact),
                                    links=links(dates + impact)))
        # Retain narrative qualifiers and dates separately from the paired table cells.
        narrative = re.sub(r"<table\b.*?</table>", "", content, flags=re.S)
        paragraphs = [text(line) for line in re.split(r"</(?:p|li|h\d)>|<br\s*/?>", narrative)
                      if text(line)]
        if not paragraphs or not re.search(r"\b20\d\d\b", text(title[1]) + " " + text(content)):
            skipped.append(text(title[1]))
            continue
        records.append(dict(title=text(title[1]), details=paragraphs, links=links(narrative),
                            impacts=impacts))
    if not records or len(tables(page)) != table_count:
        raise ValueError("Service change coverage unknown")
    return records


def parse(command, page):
    page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.S | re.I)
    stamp = re.search(r'<meta property="article:modified_time" content="([^"]+)"', page)
    if (not stamp or "</html>" not in page or "\ufffd" in page
            or f'rel="canonical" href="{URLS[command]}"' not in page
            or re.search(r"""\brel\s*=\s*(?:["'](?:[^"']*\s)?)?next\b|class=["']page-numbers""", page, re.I)):
        raise ValueError("Incomplete, paginated or unfamiliar Airtrain page")
    modified = datetime.fromisoformat(stamp[1])
    if not modified.tzinfo or modified > datetime.now(timezone.utc):
        raise ValueError("Invalid page timestamp")
    meta = provenance(URLS[command], PUBLISHER, licence=LICENCE, latest_data=stamp[1])
    skipped = []
    results = hours(page, skipped) if command == "hours" else changes(page, skipped)
    meta.update(total=len(results), paging_complete=True, timezone="Australia/Brisbane (AEST, UTC+10)",
                scope=SCOPE[command], date_basis="Page modification only. Data freshness unknown.")
    if command == "hours":
        for paragraph in re.findall(r"<p\b[^>]*>(.*?)</p>", page, re.S):
            label = plain(text(paragraph))
            if label.startswith("airtrain & tram requires a transfer"):
                meta["tram_transfer"] = text(paragraph)
            if "airtrains full timetable" in label and 'href="/timetable/"' in paragraph:
                meta["timetable_url"] = "https://www.airtrain.com.au/timetable/"
        missing = PERIODS - {row["period"] for row in results}
        for period in sorted(missing):
            meta["partial"] = True
            meta["scope"] += f" No entries listed for {period}. Hours unknown. Confirm before travelling."
    if skipped:
        meta.update(partial=True, skipped_count=len(skipped), skipped=skipped)
        meta["scope"] += f" Skipped {len(skipped)} entries including " + ", ".join(skipped) + ". Coverage unknown."
    return result_envelope(results, meta)


def display(payload):
    meta = payload["meta"]
    print(meta["source_url"], "retrieved", meta["retrieved_at"])
    print("Page modified", meta["latest_data"], meta["date_basis"])
    print(meta["total"], "records on one page.", meta["timezone"], meta["scope"])
    for key in ("tram_transfer", "timetable_url"):
        if key in meta:
            print(meta[key])
    for row in payload["results"]:
        if "route" in row:
            print(row["period"], row["route"], "first", row["first_departure"],
                  "last", row["last_departure"], "peak", row["peak_interval"],
                  "off-peak", row["off_peak_interval"])
        else:
            print("\n" + row["title"], *row["details"], sep="\n")
            for item in [row, *row["impacts"]]:
                if "dates" in item:
                    print(item["dates"], "—", item["travel_changes"])
                for link in item["links"]:
                    print("  ", link["label"], link["url"])


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__)
    parser.add_argument("command", choices=URLS)
    parser.add_argument("--json", action="store_true")
    url = URLS.get(argv[0], URLS["hours"]) if argv else URLS["hours"]
    try:
        args = parser.parse_args(argv)
        url = URLS[args.command]
        body, _, final = nzfetch.fetch_bytes(url, timeout=10, allowed_hosts={"www.airtrain.com.au"}, max_bytes=2000000)
        if final != url:
            raise ValueError("Redirected Airtrain page")
        payload = parse(args.command, body.decode("utf-8"))
    except (InputError, nzfetch.FetchError, ValueError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message = ("network error: " if code in (4, 5) else "") + str(exc)
        meta = provenance(url, PUBLISHER, licence=LICENCE)
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, meta, retry_after=getattr(exc, "retry_after", None))))
        else:
            print(url, message, file=sys.stderr)
        return code
    if args.json:
        print(json.dumps(payload, ensure_ascii=False))
    else:
        display(payload)
    return 0


if __name__ == "__main__":
    sys.exit(main())
