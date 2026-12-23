#!/usr/bin/env python3
"""Read Sounds Air's Cook Strait route, airport and Picton shuttle guides."""
import argparse
from html import unescape
import json
from pathlib import Path
import re
import sys

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://www.soundsair.com"
URLS = {"routes": ROOT + "/scheduled-flights/", "airports": ROOT + "/travel-Information/airport-guides/",
        "shuttle": ROOT + "/travel-Information/picton-shuttle/"}
HEADINGS = {"routes": "Flight Schedule for flights across NZ", "airports": "Airport Guides", "shuttle": "Picton Shuttle"}
NOTES = {"routes": "Approximate times and route frequencies only. Direction split and actual departures unknown.",
         "airports": "General check-in opening times only. Confirm final cutoff and gate with the airline.",
         "shuttle": "Picton pickup guidance only. No booking or availability check. Dollar amounts assumed NZD."}
AIRPORTS = {"Picton": "NZPN / PCN", "Nelson": "NZNS / NSN", "Blenheim": "NZWB / BHE", "Wellington": "NZWN / WLG"}


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(fragment):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def routes(page):
    blocks = re.findall(r'<div class="results-data-title text-center-xs">(.*?)</a>', page, re.S)
    if len(blocks) != 3 or page.count("Flights Per Week") != len(blocks):
        raise ValueError("Missing or changed route list")
    rows = []
    for block in blocks:
        match = re.fullmatch(r"Wellington (\w+) Flights Per Week ([1-9]\d*) Approximate flight time "
                             r"([1-9]\d* minutes)", clean(block))
        if not match or "fa-exchange" not in block:
            raise ValueError("Changed frequency or flight duration")
        rows.append(dict(endpoint_a="Wellington", endpoint_b=match[1], flights_per_week=int(match[2]),
                         approximate_duration=match[3]))
    if {r["endpoint_b"] for r in rows} != set(AIRPORTS) - {"Wellington"}:
        raise ValueError("Unexpected route coverage")
    return rows, []


def airports(page):
    panels = page.split('airport-locations">')[1:]
    rows = []
    for panel in panels:
        (name, codes), = re.findall(r'<i class="fa-info"></i>\s*([^<>]+?)\s*<small>\(([^<]+)\)</small>', panel)
        if AIRPORTS.get(name) != codes:
            raise ValueError("Unknown airport or changed codes")
        fields = re.findall(r'<div class="location-item location-cell">\s*<span class="text-uppercase">'
                            r'\s*([^<]+)</span><br>(.*?)</div>', panel, re.S)
        if [k.strip() for k, _ in fields[:4]] != ["Airport Address", "Check in", "Check-in Open", "Directions"]:
            raise ValueError("Missing or reordered airport guide")
        location, check_in, opens = [clean(body) for _, body in fields[:3]]
        if not location or not check_in or not re.fullmatch(r"[1-9]\d* (?:hours?|minutes?) (?:prior to|before) departure", opens):
            raise ValueError("Incomplete airport information")
        rows.append(dict(airport=name, codes=codes, address_and_gate=location, check_in=check_in, opens=opens))
    if len(rows) != len(AIRPORTS) or {r["airport"] for r in rows} != set(AIRPORTS):
        raise ValueError("Incomplete airport list")
    return rows, []


def shuttle(page):
    fare, = re.findall(r"<p>(Shuttle cost[^<]+)</p>", page)
    timing, = re.findall(r'<p class="alert alert-info">([^<]+)</p>', page)
    if (not re.search(r"\$[1-9]\d*\.\d{2} per person each way", fare)
            or not re.search(r"[1-9]\d* MINS PRIOR TO DEPARTURE TIME", timing) or "booked in advance" not in timing):
        raise ValueError("Missing shuttle cost, timing or booking conditions")
    # Match the operator's literal marker rows as data. Never execute page scripts.
    block, = re.findall(r"var items = \[(.*?)\];", page, re.S)
    rows = []
    for line in block.strip().splitlines():
        item = re.fullmatch(r"\['([^']+)', (-\d+\.\d+), (\d+\.\d+), 1, '([^']+)'\],?", line.strip())
        if not item:
            raise ValueError("Unexpected pickup point format")
        name, lat, lon, popup = item.groups()
        lat, lon = float(lat), float(lon)
        details = popup.replace(r"\/", "/")
        match = re.fullmatch(r'<div class="scrollFix"><p><strong>(.*?)</strong><br>(.*?)</p></div>', details)
        if (not match or match[1] != name or not clean(match[2])
                or not (-41.5 < lat < -41 and 173.8 < lon < 174.3)):
            raise ValueError("Unverified Picton pickup point")
        rows.append(dict(pickup=unescape(name), details=clean(match[2]), longitude=lon, latitude=lat))
    if len(rows) < 14 or len({r["pickup"] for r in rows}) != len(rows):
        raise ValueError("Missing or duplicated shuttle pickup points")
    return rows, [clean(fare), clean(timing)]


def lookup(args, url):
    if args.topic != "shuttle" and (args.bbox or args.format == "geojson"):
        raise InputError("Only shuttle has coordinates")
    page = nzfetch.fetch_text(url, allowed_hosts={"www.soundsair.com"}, timeout=12, max_bytes=500_000)
    if (page.count("</html>") != 1 or "\ufffd" in page or re.search(r"""rel=['"]next['"]""", page, re.I)
            or re.findall("<h1[^>]*>(.*?)</h1>", page) != [HEADINGS[args.topic] + " - Sounds Air"]):
        raise ValueError("Expected one complete Sounds Air page")
    rows, conditions = {"routes": routes, "airports": airports, "shuttle": shuttle}[args.topic](page)
    meta = provenance(url, "Sounds Air", licence="Copyright Sounds Air")
    meta.update(total=len(rows), source_date=None, paging_complete=True, timezone="Pacific/Auckland",
                conditions=conditions, warning="Undated guide. " + NOTES[args.topic])
    if args.bbox:
        west, south, east, north = args.bbox
        rows = [r for r in rows if west <= r["longitude"] <= east and south <= r["latitude"] <= north]
        if not rows:
            raise InputError("No published pickup points in that box")
    meta["returned"] = len(rows)
    if args.format == "geojson":
        return geojson_envelope([{"type": "Feature", "properties": r,
                                  "geometry": {"type": "Point", "coordinates": [r["longitude"], r["latitude"]]}}
                                 for r in rows], meta)
    return result_envelope(rows, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("topic", choices=URLS)
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    url = ROOT
    try:
        args = parser.parse_args(argv)
        url = URLS[args.topic]
        result = lookup(args, url)
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        result = error_envelope(code, f"Sounds Air information unknown: {exc}", provenance(url, "Sounds Air"),
                                retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv or any(a == "--format" or a.startswith("--format=") for a in argv):
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(url, result["error"]["message"], file=sys.stderr)
    else:
        meta = result["meta"]
        print(f"Sounds Air | {meta['returned']} of {meta['total']} | Pacific/Auckland | {meta['warning']}")
        for note in meta["conditions"]:
            print(note)
        for row in result["results"]:
            print(" | ".join(f"{key.replace('_', ' ')}: {value}" for key, value in row.items()))
        print(f"{url} | Retrieved {meta['retrieved_at']}")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
