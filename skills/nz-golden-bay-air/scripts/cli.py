#!/usr/bin/env python3
"""Read Golden Bay Air seasonal schedules and fare tables by route."""
import argparse
from collections import Counter
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from nztime import NZ
import nzfetch

URL = "https://goldenbayair.co.nz/flights/scheduled-flights"
OWNER = "Golden Bay Air Limited"
ZONE = "Pacific/Auckland"
ROUTES = {"wellington-takaka": "Wellington⇄Takaka", "nelson-takaka": "Nelson⇄Takaka",
          "karamea-takaka": "Karamea⇄Takaka", "karamea-nelson": "Karamea→Nelson"}
WARNING = ("Table labels only. Dates may be inconsistent or missing. Holiday changes possible. "
           "Actual operation, seat availability and final fares unknown.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def route_key(value):
    pair = plain(re.sub(r"[→⇄]", " ", value)).replace(" to ", " ")
    for key, label in ROUTES.items():
        if "⇄" in value and "⇄" not in label:
            continue
        names = plain(key).split()
        if pair == " ".join(names) or ("⇄" in label and pair == " ".join(reversed(names))):
            return key
    raise argparse.ArgumentTypeError("Use a published route, e.g. nelson-takaka")


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def table_rows(section):
    rows = re.findall(r"<tr>(.*?)</tr>", section, re.S)
    if not rows or len(rows) != section.count("<tr"):
        raise ValueError("Missing or incomplete table rows")
    for row in rows:
        cells = re.findall(r"<t[dh]\b([^>]*)>(.*?)</t[dh]>", row, re.S)
        if not cells or len(cells) != len(re.findall(r"<t[dh]\b", row)):
            raise ValueError("Missing or incomplete cells")
        yield cells[0][0], [clean(value) for _, value in cells]


def timetable(section, direction, skipped):
    heading, = re.findall(r"^\s*<div>(.*?)</div>", section, re.S)
    if clean(heading) != direction.replace("→", " Flight "):
        raise ValueError("Unexpected flight direction")
    head, body = section.split("</thead>")
    # The next heading starts inside a spanning cell in the Karamea table.
    if direction == "Karamea→Takaka" and re.search(r'<tr>\s*<td colspan="4">\s*$', body):
        body = body.rsplit("<tr>", 1)[0]
    else:
        body, _ = body.split("</tbody>")
    if clean(head.split("<thead>")[1]) != "Period Depart Arrive Days":
        raise ValueError("Changed schedule columns")
    flights, notes = [], []
    counts = Counter()
    carry = False
    starred = False
    for attrs, cells in table_rows(body):
        if len(cells) == 3 and cells[0].startswith("*") and cells[1:] == ["", ""]:
            if carry:
                raise ValueError("Footnote interrupts shared period")
            notes.append(cells[0])
            continue
        if carry:
            if len(cells) == 4 or attrs:
                raise ValueError("Broken shared period")
            fields = cells
            carry = False
        else:
            if (attrs.strip() not in ("", 'rowspan="2"')
                    or (len(cells) == 3 and re.match(r"\d+:\d+", cells[0]))):
                raise ValueError("Changed schedule layout")
            period, *fields = cells
            carry = bool(attrs.strip())
        starred |= "*" in cells[-1]
        try:
            depart, arrive, days = fields
            bounds = re.fullmatch(r"(\d{1,2} [A-Z][a-z]{2})-(\d{1,2} [A-Z][a-z]{2})(?: \d{2})?", period)
            if not bounds:
                raise ValueError("Changed schedule period")
            # Validate month and day against a leap year without inferring the season year.
            for bound in bounds.groups():
                datetime.strptime(bound + " 2000", "%d %b %Y")
            if days in ("Contact us", "No Flights"):
                if (depart, arrive) not in (("", ""), ("–", "–")):
                    raise ValueError("Inconsistent non-flight row")
                depart = arrive = None
                key = (period, None)
                counts[key] += 1
            else:
                departure = datetime.strptime(depart, "%I:%M%p")
                key = (period, departure.time())
                counts[key] += 1
                if not days or not all(re.fullmatch(r"(Mo|Tu|We|Th|Fr|Fri|Sa|Su|Daily)\*?", day)
                                       for day in days.split()):
                    raise ValueError("Unknown operating day")
                if datetime.strptime(arrive, "%I:%M%p") <= departure:
                    raise ValueError("Unexpected flight times")
        except ValueError as exc:
            skipped.append(dict(direction=direction, period=period, depart=fields[0] if fields else None,
                                reason=str(exc)))
            continue
        flights.append((key, dict(period=period, depart=depart, arrive=arrive, days=days)))
    verified = []
    for key, flight in flights:
        if counts[key] > 1:
            skipped.append(dict(direction=direction, period=flight["period"], depart=flight["depart"],
                                reason="Repeated departure"))
        else:
            verified.append(flight)
    if carry or not verified or bool(notes) != starred:
        raise ValueError("Incomplete schedule")
    return dict(direction=direction, rows=verified, footnotes=notes)


def fares(section, route, directions, skipped):
    if not clean(section).startswith("Fares and Baggage") or section.count("<table") != 1:
        raise ValueError("Missing fare table")
    table, tail = section.split("</table>")
    matrix = [cells for _, cells in table_rows(table)]
    headers, *prices = matrix
    if route == "Wellington⇄Takaka":
        valid = headers == ["Adult", "Child (2-11yr)", "Infant (<2yr)"] and len(prices) == 1
        offset = 0
    else:
        seasonal = route == "Karamea⇄Takaka"
        valid = (headers == (["", "Nov-Apr", "May/Oct"] if seasonal else ["", "Standard"])
                 and [row[0] for row in prices] == (directions if seasonal else [route]))
        offset = 1
    if not valid:
        raise ValueError("Changed fare columns or directions")
    matrix = [headers]
    for row in prices:
        if len(row) != len(headers) or not all(
                re.fullmatch(r"Free|\$\d+(?:\.\d{2})?pp", x) for x in row[offset:]):
            skipped.append(dict(direction=row[0] if offset else route, reason="Invalid fare row"))
        else:
            matrix.append(row)
    notes = [clean(n) for n in re.findall(r"<li>(.*?)</li>", tail, re.S)]
    if ("Baggage allowance" not in clean(tail) or len(notes) != tail.count("<li") or
            not any(n.startswith("Baggage allowance") for n in notes) or
            not any(n.startswith("Fares $") if route == "Wellington⇄Takaka" else n.startswith("Min ")
                    for n in notes)):
        raise ValueError("Missing fare conditions")
    return matrix, notes


def parse_tab(tab, route, today, skipped=None):
    if skipped is None:
        skipped = []
    intro, *parts = tab.split('<div class="titleborder2">')
    name, = re.findall(r"<h2>(.*?) Scheduled Flights</h2>", intro)
    if clean(name) != route:
        raise ValueError("Unknown route")
    label, = re.findall(r'<ul class="fa-ul calendar">\s*<li>(.*?)</li>\s*</ul>', intro, re.S)
    start, end = [datetime.strptime(d, "%d %b %Y").date() for d in clean(label).split("–")]
    if start > end:
        raise ValueError("Reversed season dates")
    directions = [route] if "→" in route else [route.replace("⇄", "→"), "→".join(route.split("⇄")[::-1])]
    if len(parts) != len(directions) + 1:
        raise ValueError("Changed set of route tables")
    schedules = []
    expected_rows = {"Wellington⇄Takaka": 19, "Nelson⇄Takaka": 4,
                     "Karamea⇄Takaka": 5, "Karamea→Nelson": 4}
    for part, direction in zip(parts, directions):
        before = len(skipped)
        schedule = timetable(part, direction, skipped)
        if len(schedule["rows"]) + len(skipped) - before != expected_rows[route]:
            raise ValueError("Incomplete or changed seasonal timetable")
        schedules.append(schedule)
    matrix, notes = fares(parts[-1], route, directions, skipped)
    if route == "Wellington⇄Takaka":
        holiday, = [clean(p) for p in re.findall("<p[^>]*>(.*?)</p>", intro, re.S) if "public holidays" in p]
        notes.insert(0, holiday)
        periods = {r["period"] for s in schedules for r in s["rows"]}
        if "18 Dec-3 Jan 26" in periods and end.year == 2027:
            notes.append("Ambiguous year in 18 Dec-3 Jan 26. Confirm with operator.")
        if {"4 Jan-14 Mar", "16 Mar-3 Apr"} <= periods:
            notes.append("Gap between labels on 15 March. Service unknown.")
    if route == "Karamea→Nelson":
        stop, = re.findall(r"[^.]*stopover[^.]*\.", clean(intro))
        notes.insert(0, stop.strip())
    return dict(route=route, season_from=start.isoformat(), season_to=end.isoformat(),
                schedules=schedules, fare_table=matrix, notes=notes)


def parse(text, today, skipped=None):
    if "</html>" not in text or "\ufffd" in text or re.search(r"""rel=['"]next['"]""", text):
        raise ValueError("Incomplete or paged schedule")
    content, _ = text.split("<!-- END Tabs -->")
    tabs = content.split('<div class="tab-pane')[1:]
    if len(tabs) != len(ROUTES):
        raise ValueError("Incomplete route list")
    return [parse_tab(tab, route, today, skipped) for tab, route in zip(tabs, ROUTES.values())]


def lookup(route=None):
    body, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={"goldenbayair.co.nz"}, timeout=12,
                                        max_bytes=500_000, expect_json=False)
    if final.rstrip("/") != URL:
        raise ValueError("Redirect changed the schedule page")
    text = body.decode("utf-8")
    today = datetime.now(NZ).date()
    skipped = []
    rows = parse(text, today, skipped)
    matches = [r for r in rows if not route or r["route"] == ROUTES[route]]
    meta = provenance(URL, OWNER, licence="Golden Bay Air Limited copyright. All rights reserved.")
    meta.update(total=len(rows), returned=len(matches), paging_complete=True, timezone=ZONE,
                currency="NZD (assumed)", warning=WARNING, partial=bool(skipped),
                skipped_count=len(skipped), skipped=skipped)
    labels = re.findall(r'<label for="(?:Adults|Children|Infants)">(.*?)</label>', text)
    if len(labels) == 3:
        meta["passenger_labels"] = [clean(label) for label in labels]
    if any(not r["season_from"] <= today.isoformat() <= r["season_to"] for r in matches):
        meta["warning"] += " Outside published season for one or more routes. Check dates."
    return result_envelope(matches, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("route", nargs="?", type=route_key, choices=ROUTES)
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        data = lookup(args.route)
    except (ValueError, IndexError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        message = f"Schedule unknown. {exc}"
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"network error: {exc}. Schedule unknown."
        data = error_envelope(code, message, provenance(URL, OWNER), retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(URL, data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{OWNER} | {URL} | retrieved {meta['retrieved_at']}")
        print(f"{meta['returned']}/{meta['total']} routes | {ZONE} | {meta['currency']}")
        print(meta["warning"])
        if meta["partial"]:
            print("Skipped rows", meta["skipped_count"], meta["skipped"])
        if "passenger_labels" in meta:
            print("Passenger labels", *meta["passenger_labels"], sep=" | ")
        for row in data["results"]:
            print(row["route"], row["season_from"], "to", row["season_to"])
            for schedule in row["schedules"]:
                print(schedule["direction"], "| Period | Depart | Arrive | Days")
                for flight in schedule["rows"]:
                    print(" | ".join(x or "–" for x in flight.values()))
                for note in schedule["footnotes"]:
                    print(note)
            for line in row["fare_table"]:
                print(" | ".join(line))
            print(*row["notes"], sep="\n")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
