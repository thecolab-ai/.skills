#!/usr/bin/env python3
"""Read one Great Journeys New Zealand route timetable."""
import argparse
import html
import json
import re
import sys
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://www.greatjourneysnz.com/scenic-trains/"
PUBLISHER = "KiwiRail Holdings Limited (Great Journeys New Zealand)"
LICENCE = "Personal use only. See https://www.greatjourneysnz.com/terms-and-conditions/"
TRAINS = {
    "northern-explorer": ("Northern Explorer", "Auckland", "Wellington"),
    "coastal-pacific": ("Coastal Pacific", "Christchurch", "Picton"),
    "tranzalpine": ("TranzAlpine", "Christchurch", "Greymouth"),
}


class InputError(ValueError):
    pass


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


class Timetable(HTMLParser):
    def __init__(self):
        super().__init__()
        self.boards = []

    def handle_starttag(self, tag, attrs):
        if tag == "app-timetable":
            self.boards.append(dict(attrs))


def operating_notes(page, name, key):
    # Coastal Pacific has a second content block inside the timetable section.
    prefix = page.partition("<app-timetable")[0]
    _, heading, section = prefix.partition(f"Catching the {name} train")
    blocks = re.findall(r'<div class="block__content">(.*?)</div>', section, re.S)
    notes = [" ".join(html.unescape(re.sub(r"<[^>]*>", " ", block)).split())
             for block in blocks]
    text = " ".join(notes).casefold()
    markers = {
        "northern-explorer": ("southbound", "northbound", "monday", "sunday"),
        "coastal-pacific": ("seasonal", "september", "april"),
        "tranzalpine": ("daily", "christmas"),
    }
    if not heading or not all(word in text for word in markers[key]):
        raise ValueError("Missing or changed operating days")
    return notes


def clock(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d\d:\d\d [AP]M", value):
        raise ValueError("Missing or changed station time")
    return datetime.strptime(value, "%I:%M %p").strftime("%H:%M")


def direction(legs, start, end):
    if not isinstance(legs, list) or not legs:
        raise ValueError("Missing direction")
    stops = [{"station": start, "arrival": None}]
    for leg in legs:
        if not isinstance(leg, dict) or leg.get("origin") != stops[-1]["station"]:
            raise ValueError("Disconnected timetable")
        dest = leg.get("dest")
        if not isinstance(dest, str) or not dest.strip() or any(s["station"] == dest for s in stops):
            raise ValueError("Missing or repeated station")
        depart, arrive = clock(leg.get("depart")), clock(leg.get("arrive"))
        if depart < (stops[-1]["arrival"] or "") or arrive <= depart:
            raise ValueError("Station times out of sequence")
        stops[-1]["departure"] = depart
        stops.append({"station": dest, "arrival": arrive})
    if stops[-1]["station"] != end:
        raise ValueError("Incomplete direction")
    stops[-1]["departure"] = None
    return {"from": start, "to": end, "stop_count": len(stops), "stops": stops}


def parse(page, key):
    name, start, end = TRAINS[key]
    parser = Timetable()
    parser.feed(page)
    parser.close()
    if len(parser.boards) != 1 or "</app-timetable>" not in page or "</html>" not in page:
        raise ValueError("Expected one complete timetable page")
    board = parser.boards[0]
    if board.get("origin") != start or board.get("destination") != end:
        raise ValueError("Unexpected route")
    data = json.loads(board.get("v-bind") or "{}")
    if not isinstance(data, dict):
        raise ValueError("Invalid timetable data")
    directions = [direction(data.get("outboundData"), start, end),
                  direction(data.get("inboundData"), end, start)]
    stations = [[s["station"] for s in row["stops"]] for row in directions]
    if stations[0] != stations[1][::-1]:
        raise ValueError("Station lists differ between directions")
    return {
        "train": name, "timezone": "Pacific/Auckland",
        "operating_notes": operating_notes(page, name, key),
        "data_date": None, "freshness": "unknown", "direction_count": len(directions),
        "paging_complete": True, "directions": directions,
    }


def display(record, meta):
    print(f"{record['train']} | Scheduled times, Pacific/Auckland | Update date unknown")
    for note in record["operating_notes"]:
        print(note)
    for row in record["directions"]:
        print(f"\n{row['from']} to {row['to']} ({row['stop_count']} stops)")
        print(f"{'Station':28} Arrive  Depart")
        for stop in row["stops"]:
            print(f"{stop['station']:28} {stop['arrival'] or '-':7} {stop['departure'] or '-'}")
    print(f"\nBoth directions | {meta['source_url']} | Retrieved {meta['retrieved_at']}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("train", choices=TRAINS)
    parser.add_argument("--json", action="store_true")
    url = ROOT + "train-timetables/"
    try:
        args = parser.parse_args(argv)
        url = ROOT + args.train + "-train/timetable/"
        page = nzfetch.fetch_text(url, timeout=10, allowed_hosts={"www.greatjourneysnz.com"})
        record = parse(page, args.train)
    except InputError as exc:
        code, message, retry = 2, str(exc), None
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = f"network error: {exc}", exc.retry_after
    except (ValueError, RecursionError) as exc:
        code, message, retry = 6, f"Timetable format error: {exc}", None
    else:
        meta = provenance(url, PUBLISHER, licence=LICENCE)
        if args.json:
            print(json.dumps(result_envelope([record], meta), ensure_ascii=False))
        else:
            display(record, meta)
        return 0
    if "--json" in argv:
        meta = provenance(url, PUBLISHER, licence=LICENCE)
        print(json.dumps(error_envelope(code, message, meta, retry_after=retry)))
    else:
        print(f"{url} | {message}", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
