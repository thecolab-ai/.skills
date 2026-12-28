#!/usr/bin/env python3
"""Read published Akaroa French Connection visitor information."""
import argparse
from datetime import datetime
import html
import re
import json
from pathlib import Path
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import nztime  # noqa: E402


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


URL = "https://www.akaroabus.co.nz/tours"
OWNER = "Akaroa French Connection"
LICENCE = "Copyright Akaroa French Connection. No open licence identified."
HOME = "https://www.akaroabus.co.nz/"
DIRECTIONS = {"to-akaroa": "Christchurch to Akaroa", "to-christchurch": "Akaroa to Christchurch"}
SCOPE = ("Indicative timetable only. Times assumed Pacific/Auckland. The headline can omit the first stop. "
         "Fare and schedule dates, live service, seat availability and pickup changes unknown.")
CLOCK = r"(?:1[012]|[1-9])\.[0-5]\d[ap]m"


def text(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def matches_stop(query, stop):
    # Expand the printed name, so partial spellings also work in either direction.
    name = plain(stop)
    return (query in name or query in name.replace("haslwell", "halswell").replace("duvachelle", "duvauchelle")
            or query in name.replace("halswell", "haslwell").replace("duvauchelle", "duvachelle"))


def stop_line(line):
    parts = re.split(r"\s+[-‐‑‒–—―−]\s+(?=[^ ]*$)", text(line))
    if len(parts) != 2 or not re.fullmatch(CLOCK, parts[1]):
        return None
    stop, clock = parts
    hour, minute = map(int, clock[:-2].split("."))
    minutes = (hour % 12 + 12 * clock.endswith("pm")) * 60 + minute
    return stop, clock, minutes


def timetable(page, direction, skipped, headline):
    if (page.count("</html>") != 1 or page.count('class="faq__item"') != 2 or "\ufffd" in page
            or re.search(r'\brel\s*=\s*(?:["\x27](?:[^"\x27]*\s)?)?next\b|pagination', page, re.I)):
        raise ValueError("Missing or paged schedule")
    blocks = page.split('<div class="faq__item">')[1:]
    notes, = [text(p) for p in re.findall(r'<p class="text-center">(.*?)</p>', page, re.S)
              if plain(text(p)).startswith("please note our bus")]
    if "booking" not in plain(notes) or "operates a daily shuttle" not in plain(text(page)) or len(blocks) != 2:
        raise ValueError("Changed frequency or stop conditions")
    routes = {}
    endpoints = set()
    for key, block in zip(DIRECTIONS, blocks):
        title, = re.findall(r"<h5>([^<]+ to [^<]+)</h5>", block)
        panel, = re.findall(r'<div class="faq__answer typography">(.*?)</div>', block, re.S)
        lines = re.findall(r"<p>(.*?)</p>", panel, re.S)
        if plain(title) != plain(DIRECTIONS[key]) or len(lines) != 10 or panel.count("<p") != len(lines):
            raise ValueError("Changed direction or incomplete stops")
        routes[key] = []
        parsed = [stop_line(line) for line in lines]
        # A final time corroborated by the headline takes precedence over a later intermediate stop.
        arrival = parsed[-1] if key == direction else None
        if arrival and plain(headline).split()[-1] != arrival[1]:
            arrival = None
        last = -1
        for index, entry in enumerate(parsed):
            # One mistyped late time must not suppress the rest of the trip.
            following = [item[2] for item in parsed[index + 1:] if item]
            if (not entry or entry[2] <= last or
                    (arrival and index < len(lines) - 1 and entry[2] >= arrival[2]) or
                    (len(following) >= 2 and entry[2] > max(following[:2]))):
                if key == direction:
                    label = entry[0] if entry else text(lines[index]) or "unnamed"
                    skipped.append(f"stop {index + 1} ({label})")
                continue
            stop, clock, last = entry
            if (key == "to-akaroa" and index == len(lines) - 1) or (key == "to-christchurch" and index == 0):
                endpoints.add(plain(stop))
            routes[key].append(dict(stop=stop, time=clock))
        if not routes[key] and key == direction:
            raise ValueError("No readable stops for this direction")
    if len(endpoints) > 1:
        raise ValueError("Akaroa stop disagreement")
    return routes[direction], notes


def fetch_page(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"www.akaroabus.co.nz"}, timeout=12, max_bytes=1_000_000)
    if final != url:
        raise ValueError("Redirected operator page")
    return re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", body.decode("utf-8"), flags=re.I | re.S)


def overview(page, direction):
    if (page.count("</html>") != 1 or "\ufffd" in page or re.search(r'\brel\s*=\s*(?:["\x27](?:[^"\x27]*\s)?)?next\b|pagination', page, re.I)):
        raise ValueError("Incomplete operator overview")
    price, = re.findall(r"<h2>Premium Scenic Service (\$\d+(?:\.\d{2})?) Adult Return</h2>", page)
    labels = [text(x) for x in re.findall(r'<h3 class="text-center">(Departs .*?)</h3>', page, re.S)]
    if len(labels) != 2:
        raise ValueError("Incomplete departure summary")
    for route, label in zip(DIRECTIONS.values(), labels):
        start, end = route.split(" to ")
        if not re.fullmatch(f"departs {plain(start)} {CLOCK} arrives {plain(end)} {CLOCK}", plain(label)):
            raise ValueError("Changed headline route")
    update, = re.findall(r'<p class="text-center"><strong>TRAVELLER INFORMATION UPDATE:(.*?)</p>', page, re.S)
    notice = text(update)
    date, = re.findall(r"As of the (\d{1,2})(?:th|st|nd|rd) of ([A-Za-z]+) (\d{4})", notice)
    stamp = datetime.strptime(" ".join(date), "%d %B %Y").date()
    if "collection point" not in notice or stamp > nztime.now().date():
        raise ValueError("Missing or future pickup update")
    return dict(adult_return=price, currency="NZD", headline=dict(zip(DIRECTIONS, labels))[direction],
                pickup_notice=notice, notice_date=stamp.isoformat())


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("direction", choices=DIRECTIONS)
    parser.add_argument("--stop", help="part of a stop name, e.g. Barry’s Bay")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        query = plain(args.stop)
        if args.stop is not None and not query:
            raise InputError("Provide a stop name")
        page = fetch_page(URL)
        skipped = []
        info = overview(fetch_page(HOME), args.direction)
        rows, notes = timetable(page, args.direction, skipped, info["headline"])
        scenic = [text(p) for p in re.findall(r"<p>(.*?)</p>", page, re.S)
                  if "operates a daily shuttle" in plain(text(p)) and "scenic stops" in plain(text(p))]
        if scenic:
            info["scenic_note"] = scenic[0]
            stops = re.findall(r'<div class="pathway__body">\s*<h4>(.*?)</h4>', page, re.S)
            if stops:
                info["scenic_stops"] = [text(stop) for stop in stops]
        if query:
            rows = [r for r in rows if matches_stop(query, r["stop"])]
            if not rows:
                if skipped:
                    raise ValueError("Cannot verify stop. Skipped " + ", ".join(skipped))
                raise InputError("Stop not listed in this direction's timetable")
    except InputError as exc:
        code, message, retry = 2, str(exc), None
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = f"network error: {exc}", exc.retry_after
    except ValueError as exc:
        code, message, retry = 6, f"Check coach timetable or overview: {exc}", None
    else:
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data="unknown")
        meta.update(**info, direction=DIRECTIONS[args.direction], total=len(rows), paging_complete=True,
                    conditions=notes, frequency="daily", overview_url=HOME, timezone="Pacific/Auckland", scope=SCOPE)
        if skipped:
            meta.update(partial=True, skipped_count=len(skipped), skipped=skipped)
            meta["scope"] += f" Skipped {len(skipped)} entries including " + ", ".join(skipped) + "."
        if args.json:
            print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
        else:
            count = "1 stop" if len(rows) == 1 else f"{len(rows)} stops"
            print(f"{meta['direction']} | daily | {count}", meta["scope"], notes, info["pickup_notice"],
                  info["headline"], f"Adult return NZD {info['adult_return']}", sep="\n")
            if "scenic_note" in info:
                print(info["scenic_note"])
            if "scenic_stops" in info:
                print("Scenic stops |", ", ".join(info["scenic_stops"]))
            for row in rows:
                print(row["stop"], row["time"], sep=" | ")
            print(URL, HOME, "Retrieved " + meta["retrieved_at"], sep="\n")
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(URL, OWNER, licence=LICENCE), retry_after=retry)))
    else:
        print(f"{URL} | {message}", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
