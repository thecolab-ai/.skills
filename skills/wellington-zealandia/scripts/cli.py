#!/usr/bin/env python3
"""Read one Zealandia Te Māra a Tāne visitor page."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://www.visitzealandia.com/visit/plan-your-visit/"
OWNER = "Karori Sanctuary Trust"
LICENCE = "Personal non-commercial use only. https://www.visitzealandia.com/terms-and-conditions/"
PAGES = {
    "tracks": ("track-updates/", "Track updates"),
    "admission": ("tickets-and-tours/general-admission/", "General Admission"),
    "shuttle": ("getting-here/", "Getting here"),
    "hours": ("", "Plan your visit"),
}
STOPS = ("Wakefield St (Tākina)", "top of Cable Car")
WARNING = ("Page update date unknown. Listings may be outdated. Current access, conditions "
           "and availability are unknown.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def one(pattern, body):
    matches = re.findall(pattern, body, re.S)
    if len(matches) != 1 or not clean(matches[0]):
        raise ValueError("Missing or repeated visitor information")
    return matches[0]


def elements(tag, body):
    start = rf"<{tag}\b[^>]*>"
    values = re.findall(start + rf"(.*?)</{tag}>", body, re.S)
    if not values or len(values) != len(re.findall(start, body)):
        raise ValueError(f"Missing or incomplete {tag} elements")
    return values


def table(markup, headers):
    head, *body = elements("tr", markup)
    if ([clean(c) for c in elements("th", head)] != headers or not body
            or re.search(r'colspan|rowspan', markup)):
        raise ValueError("Unexpected columns or empty table")
    rows = []
    for row in body:
        values = [clean(c) for c in elements("td", row)]
        if len(values) != len(headers) or not all(values) or clean(row) != " ".join(values):
            raise ValueError("Missing or changed table cells")
        rows.append(values)
    if len({r[0] for r in rows}) != len(rows):
        raise ValueError("Repeated table entry")
    return rows


def notes(body):
    return [clean(v) for v in re.findall(r'<div class="sk-table__note">(.*?)</div>', body, re.S)]


def tracks(body, meta):
    markup, = elements("table", body)
    rows = table(markup, ["Track", "Status"])
    if "Updated every day" not in clean(body) or rows[-1][0] != "All other tracks":
        raise ValueError("Cannot verify daily track table coverage")
    meta["stated_frequency"] = "Updated every day"
    return [dict(track_group=group, listed_status=label) for group, label in rows]


def admission(body, meta):
    markup, = elements("table", body)
    rows = table(markup, ["Admission type", "New Zealanders", "International visitors"])
    categories = ["Adult", "Child", "Concession", "Pre-school", "Family"]
    if [r[0].split()[0] for r in rows] != categories:
        raise ValueError("Admission categories changed")
    definition, = notes(body)
    if "New Zealanders" not in definition or "International visitors" not in definition:
        raise ValueError("Missing visitor definitions")
    validity = one(r'<p\b[^>]*>(General Admission tickets are valid [^<]+)</p>', body)
    meta.update(currency="NZD", visitor_definitions=definition, validity=clean(validity))
    for _, local, international in rows:
        if not all(re.fullmatch(r"FREE|\$\d+\.\d{2}", v) for v in (local, international)):
            raise ValueError("Unexpected admission price")
    return [dict(ticket=name, new_zealanders=local, international_visitors=international)
            for name, local, international in rows]


def shuttle(body, meta):
    tables = elements("table", body)
    conditions = notes(body)
    if len(tables) != 2 or len(conditions) != 2 or not all(conditions):
        raise ValueError("Missing timetable or schedule conditions")
    meta["service"] = clean(one(r'<p\b[^>]*>([^<]*shuttles pick up [^<]*FREE[^<]*)</p>', body))
    meta["priority"] = clean(one(r'<p\b[^>]*>(Priority seating [^<]*)</p>', body))
    result = []
    for markup, stop, note in zip(tables, STOPS, conditions):
        directions = [f"From {stop} to Zealandia", f"From Zealandia to {stop}"]
        rows = table(markup, directions)
        for direction, column in zip(directions, zip(*rows)):
            times = [v for v in column if v != "-"]
            clocks = [datetime.strptime(v, "%I:%M %p") for v in times]
            if not clocks or clocks != sorted(set(clocks)):
                raise ValueError("Incomplete, unordered or duplicate departures")
            result.append(dict(direction=direction, departures=times, note=note))
    return result


def hours(body, meta):
    block = one(r'<h2>\s*Opening Hours\s*</h2>(.*?)</div>', body)
    days, sanctuary, cafe, *extra = elements("p", block)
    meta["days"] = clean(days)
    meta["after_hours_notes"] = [clean(p) for p in extra]
    if not meta["days"] or not all(meta["after_hours_notes"]) or not extra:
        raise ValueError("Missing opening days or after-hours conditions")
    lines = re.split(r'<br\s*/?>', sanctuary + "<br/>" + cafe)
    labels = ["Sanctuary", "Last entry", "Café open", "Kitchen closes"]
    rows = []
    for label, line in zip(labels, lines, strict=True):
        name, _, value = clean(line).partition(":")
        if name.strip() != label or not re.fullmatch(r"\d{1,2}:\d\d[ap]m(?:[–-]\d{1,2}:\d\d[ap]m)?", value.strip()):
            raise ValueError("Changed opening hours")
        for clock in re.split("[–-]", value.strip()):
            datetime.strptime(clock, "%I:%M%p")
        rows.append(dict(service=label, hours=value.strip()))
    return rows


def parse(page, command):
    if "</html>" not in page or "\ufffd" in page or re.search(r'rel="next"|[?&]page=|load more', page, re.I):
        raise ValueError("Incomplete or paginated visitor page")
    body = one(r"<main\b[^>]*>(.*?)</main>", page)
    path, title = PAGES[command]
    if clean(one(r"<h1\b[^>]*>(.*?)</h1>", body)) != title:
        raise ValueError("Unexpected Zealandia page")
    meta = provenance(ROOT + path, OWNER, licence=LICENCE)
    meta.update(source_date=None, warning=WARNING, timezone="Pacific/Auckland")
    parser = {"tracks": tracks, "hours": hours, "admission": admission, "shuttle": shuttle}[command]
    rows = parser(body, meta)
    meta.update(total=len(rows), paging_complete=True)
    return result_envelope(rows, meta)


def display(data):
    meta = data["meta"]
    print(f"{OWNER} | {meta['source_url']} | retrieved {meta['retrieved_at']}")
    print(f"{meta['total']} rows, full page | Pacific/Auckland | {WARNING}")
    for key in ("stated_frequency", "currency", "visitor_definitions", "validity", "days", "service", "priority"):
        if key in meta:
            print(meta[key])
    for row in data["results"]:
        print(" | ".join(f"{key}: {', '.join(v) if isinstance(v, list) else v}" for key, v in row.items()))
    for note in meta.get("after_hours_notes", []):
        print(note)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("command", choices=PAGES)
    parser.add_argument("--json", action="store_true")
    url = ROOT
    try:
        args = parser.parse_args(argv)
        url += PAGES[args.command][0]
        page = nzfetch.fetch_text(url, allowed_hosts={"www.visitzealandia.com"}, timeout=12, max_bytes=500_000)
        data = parse(page, args.command)
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message = f"network error: {exc}" if code in (4, 5) else str(exc)
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, provenance(url, OWNER),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(message, file=sys.stderr)
        return code
    if args.json:
        print(json.dumps(data, ensure_ascii=False))
    else:
        display(data)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
