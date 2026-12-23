#!/usr/bin/env python3
"""Read Northland Ferries' posted timetables and fares, one crossing at a time."""
import argparse
from datetime import datetime, timedelta, timezone
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

ROOT = "https://northlandferries.co.nz/"
BAY = ROOT + "bay-of-islands-ferry/"
URLS = {"paihia-russell": BAY, "opua-okiato": BAY, "rawene-narrows": ROOT + "hokianga-ferry/"}
DIRECTIONS = {
    "paihia-russell": ["Paihia -> Russell", "Russell -> Paihia"],
    "opua-okiato": ["Opua - Okiato", "Okiato - Opua"],
    "rawene-narrows": ["Northbound Ferry - Rawene to Narrows", "Southbound Ferry - Narrows to Rawene"],
}
TIME = r"(?:0?[1-9]|1[012])[:.][0-5]\d[ap]m"
LICENCE = "© Northland Ferries. Reuse licence unknown. " + ROOT + "terms-and-conditions/"


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def text(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def blocks(body, tag):
    return [text(item) for item in re.findall(fr"<{tag}\b[^>]*>(.*?)</{tag}>", body, re.S)]


def sections(body, tag):
    parts = re.split(fr"<{tag}\b[^>]*>(.*?)</{tag}>", body, flags=re.S)
    return parts[0], [(text(h), b) for h, b in zip(parts[1::2], parts[2::2])]


def require(condition):
    if not condition:
        raise ValueError("Incomplete or changed timetable or fares")


def departures(body, hokianga):
    table, = re.findall(r"<table\b[^>]*>(.*?)</table>", body, re.S)
    rows = [blocks(row, "td") for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)]
    if hokianga:
        header = rows.pop(0)
        require(header == ["Weekdays", "Weekends (and public holidays)"])
    else:
        header = ["Departures"]
    require(len(rows) == 8 and all(len(row) == len(header) * 2 for row in rows))
    result = {}
    for i, label in enumerate(header):
        # The operator prints down each column, with one early weekday-only sailing.
        times = []
        for col in (i * 2, i * 2 + 1):
            for index, row in enumerate(rows):
                value = row[col]
                if hokianga and index == 0 and col > 0:
                    require(not value)
                    continue
                require(re.fullmatch(TIME + r"\*?", value))
                times.append(value)
        require(len(times) == len(set(times)))
        result[label] = times
    return result


def timetables(body, route):
    _, groups = sections(body, "h4")
    require([name for name, _ in groups] == DIRECTIONS[route])
    results = []
    for name, part in groups:
        notes = [p for p in blocks(part, "p") if p]
        if route == "opua-okiato":
            crossing, first, last, frequency, terminal = notes
            require(crossing.startswith("Crossing time:") and re.fullmatch(TIME + " First ferry", first)
                    and re.fullmatch(TIME + " Last ferry", last) and "approximately" in frequency
                    and terminal.startswith("Service departs from"))
            results.append(dict(direction=name, first=first, last=last, frequency=frequency,
                                crossing=crossing, terminal=terminal))
            continue
        times = departures(part, route == "rawene-narrows")
        if route == "paihia-russell":
            require(notes[0] == "Departure times" and "season" in notes[1].lower()
                    and len(re.findall(r"\d+", notes[1])) >= 2)
            if any("*" in t for t in times["Departures"]):
                require(any(s.startswith("*") and "Waitangi" in s for s in notes[2:]))
            results.append(dict(direction=name, period=notes[1], times=times, notes=notes[2:]))
        else:
            require(notes[0].startswith("Crossing time:") and "departs from" in notes[1]
                    and "shuttle" in " ".join(notes))
            results.append(dict(direction=name, times=times, notes=notes))
    return results


def fares(body, route):
    intro, groups = sections(body, "h4")
    notes = blocks(intro, "p")
    if route == "rawene-narrows":
        require([name for name, _ in groups] == ["VEHICLE FARES", "PASSENGER ONLY FARES"])
        prices = []
        for (name, part), count in zip(groups, (4, 3)):
            start, *cards = part.split('<div class="pricing-column">')
            require(len(cards) == count)
            if count == 3:
                require("vehicle passengers" in text(start))
            lines = [text(card) for card in cards]
            require(all(re.search(r"\$\d+\*? One-Way", line) for line in lines))
            prices.append(dict(category=name, applies_to=text(start) or None, lines=lines))
        require("per axle" in text(body) and "two axles" in text(body) and "with a bed" in text(body))
        return prices, notes
    if route == "paihia-russell":
        counts = [1, 1, 1, 1, 1]
        require("Two adults" in text(body) and text(body).count("(Return)") == 3 and "(One-way)" in text(body))
    else:
        counts = [3, 1, 1, 4, 3, 4]
        require("no additional charge" in text(intro) and "one-way" in text(intro)
                and "Estimated cost only" in text(body) and "individual units" in text(body))
    require(len(groups) == len(counts))
    prices = []
    for (name, part), count in zip(groups, counts):
        lines = blocks(part, "p")
        require(name and len(lines) >= count and all(re.search(r"\$\d|Free of charge", line)
                                                      for line in lines[:count]))
        if name == "Bicycle":
            notes.extend(lines[count:])
            lines = lines[:count]
        prices.append(dict(category=name, lines=lines))
    return prices, notes


def parse(page, route, now):
    require(page.count("</html>") == 1 and 'rel="next"' not in page)
    stamp, = re.findall(r'article:modified_time" content="([^"]+)"', page)
    updated = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    require(updated.tzinfo and updated <= now)
    page = re.sub(r"<(script|style)\b.*?</\1>", "", page, flags=re.S)
    intro, groups = sections(page, "h2")
    names = [name.casefold() for name, _ in groups]
    warnings = ["Page modification date only. Current fares, service and disruptions are unverified."]
    if now - updated > timedelta(days=365):
        warnings.append("Page over a year old. These published details may be stale.")
    if route == "rawene-narrows":
        require(names == ["hokianga ferry (rawene/narrows) timetable", "ferry prices", "departure points & live tracking"])
        schedule, pricing = groups[0][1], groups[1][1]
        service = [p for p in blocks(intro, "p") if "seven days" in p or "low tides" in p]
        require(len(service) == 2)
        if re.search(r"12[.:]00am", schedule):
            warnings.append("The Hokianga table prints 12:00am among daytime sailings. The intended time is unknown.")
    else:
        require(names == ["passenger ferry timetable", "passenger ferry prices", "departure points",
                          "vehicle ferry", "vehicle ferry timetable", "vehicle ferry pricing", "departure points"])
        service = [p for p in blocks(intro, "p") if "public holidays" in p]
        require(len(service) == 1)
        if route == "paihia-russell":
            schedule, pricing = groups[0][1], groups[1][1]
            warnings.append("Use only the printed season. No service year or other season is inferred.")
        else:
            schedule, pricing = groups[4][1], groups[5][1]
            facts = blocks(groups[3][1], "p")
            require("shuttle" in facts[0] and "early morning" in facts[0] and "low tides" in facts[1])
            service.extend(facts[:2])
            warnings.append("The shuttle has different early and late intervals. No individual departures are inferred.")
    directions = timetables(schedule, route)
    prices, conditions = fares(pricing, route)
    return dict(route=route, service=service, directions=directions, fares=prices, fare_notes=conditions), stamp, warnings


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("route", choices=URLS)
    parser.add_argument("--json", action="store_true")
    url = ROOT

    def meta():
        return provenance(url, "Northland Ferries", licence=LICENCE)

    try:
        args = parser.parse_args(argv)
        url = URLS[args.route]
        page = nzfetch.fetch_text(url, allowed_hosts={"northlandferries.co.nz"}, timeout=15, max_bytes=1_000_000)
        row, stamp, warnings = parse(page, args.route, datetime.now(timezone.utc))
        return result_envelope([row], dict(meta(), total=1, paging_complete=True, latest_data=stamp,
                                            currency="NZD", timezone="Pacific/Auckland", warnings=warnings))
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta(), retry_after=exc.retry_after)
    except (ValueError, IndexError, OverflowError):
        return error_envelope(6, "Cannot verify Northland Ferries timetable and pricing. Check the source page.", meta())


def main(argv):
    data = lookup(argv)
    error = data.get("error")
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print("{publisher} | {source_url}\nModified {latest_data} | retrieved {retrieved_at}".format(**info))
        print("Pacific/Auckland | NZD | 1 route")
        row, = data["results"]
        for item in info["warnings"] + row["service"]:
            print(item)
        for direction in row["directions"]:
            print(direction["direction"], direction.get("period", ""))
            if "times" in direction:
                for label, times in direction["times"].items():
                    print(label, ", ".join(times))
                for note in direction["notes"]:
                    print(note)
            else:
                print("{crossing} | {first} | {last}\n{frequency}\n{terminal}".format(**direction))
        for note in row["fare_notes"]:
            print(note)
        for fare in row["fares"]:
            print(fare["category"], fare.get("applies_to") or "")
            for line in fare["lines"]:
                print(" ", line)
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
