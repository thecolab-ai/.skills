#!/usr/bin/env python3
"""Look up LINZ's published tidal harmonic constants for New Zealand tide stations."""
from __future__ import annotations

import argparse
from datetime import date, datetime
import io
import json
from pathlib import Path
import re
import sys
import unicodedata
import urllib.parse
import zipfile

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import cli_args  # noqa: E402
import empty_page  # noqa: E402
import nzfetch  # noqa: E402
import nztime  # noqa: E402

HOST = "www.linz.govt.nz"
PAGE = "https://www.linz.govt.nz/products-services/data/types-linz-data/sea-level-data/tide-constituents"
OWNER = "Toitū Te Whenua Land Information New Zealand"
LICENCE = "CC BY 4.0 unless otherwise specified"
CHANGED = "source schema changed: "
CAUTION = ("Constituents are provided for information only with no troubleshooting support. (LINZ) "
           "These are analysis constants, not tide times or heights, and not for navigation.")
UNITS = {
    "amplitude_cm": "centimetres",
    "phase_g_degrees": "degrees of phase lag (LINZ's column G) for clock times in New Zealand standard time, UTC+12, all year",
    "frequency_cycles_per_hour": "cycles per hour",
    "Z0": "a mean height in centimetres, not a tide. The file does not name the level it is measured from",
}
OLD_YEARS = 5
ROW = re.compile(r"\s*(\d+)\s+(\S+)\s+(\d*\.\d+)\s+(\d+)\s+(\d\d)(\d\d)/\s*(\d\d)(\d\d)\s*(-?\d*\.\d+)\s+(-?\d*\.\d+)\s*")
STATION = re.compile(r"STATION\s+(\d+)\s+TIME ZONE\s*=\s*(-?\d+)\s*,\s*LATITUDE\s*=\s*(\d{3,4})\s*,\s*LONGITUDE\s*=\s*(\d{4,5})")
WINDOW = re.compile(r"ANALYSIS OF HOURLY TIDAL HEIGHTS\s+STN\s+(\d+)\s+\d+H\s+(\d+/\d+/\d+)\s+TO\s+\d+H\s+(\d+/\d+/\d+)")
MIDDLE = re.compile(r"MIDPT\s*=\s*\d+H\s+(\d+/\d+/\d+)")


class InputError(ValueError):
    pass


class SourceError(Exception):
    def __init__(self, code: int, message: str, retry_after: str | None = None):
        super().__init__(message)
        self.code = code
        self.retry_after = retry_after


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def build_parser() -> Parser:
    parser = Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True)
    stations = sub.add_parser("stations", help="list the stations and when each was measured", allow_abbrev=False)
    stations.add_argument("words", nargs="?", help="part of a station name")
    show = sub.add_parser("show", help="the constants for one station", allow_abbrev=False)
    show.add_argument("station", help="a station name or number from stations, such as Auckland or 70")
    show.add_argument("--constituent", action="append", metavar="NAME", help="only this constituent, such as M2; may be repeated")
    across = sub.add_parser("constituent", help="one constituent at every station", allow_abbrev=False)
    across.add_argument("name", help="a constituent name, such as M2")
    for one in (stations, show, across):
        one.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def plain(value: str) -> str:
    """For matching names: LINZ runs words together (PORTTARANAKI, MARSDENPT), so spaces do not count."""
    value = unicodedata.normalize("NFKD", value)
    letters = re.sub(r"[^a-z0-9]", "", "".join(c for c in value if not unicodedata.combining(c)).casefold())
    return letters.replace("point", "pt")


def day(value: str) -> date:
    return datetime.strptime(value, "%d/%m/%y").date()


def angle(value: str, low: int, high: int) -> float | None:
    """Degrees and minutes run together, such as 3651 or 17446. None if it cannot be a New Zealand position."""
    degrees, minutes = int(value[:-2]), int(value[-2:])
    found = degrees + minutes / 60
    return round(found, 4) if minutes < 60 and low <= found <= high else None


def parse_station(name: str, text: str, today: date) -> tuple[dict, list[str]]:
    """One station file. ValueError when the station, units, window or M2 cannot be read."""
    lines = [line for line in text.splitlines() if line.strip()]
    start = next((i for i, line in enumerate(lines) if line.split() == ["NO", "NAME", "FREQUENCY", "STN", "M-Y/", "M-Y", "A", "G"]), None)
    if start is None:
        raise ValueError("the table heading is different")
    head = lines[:start]
    title = re.fullmatch(r"\s*(\S.*?)\s+Units in CM\s*", head[0]) if head else None
    if not title:
        raise ValueError("it does not say 'Units in CM'")
    place, window, middle = (next(filter(None, map(pattern.search, head)), None) for pattern in (STATION, WINDOW, MIDDLE))
    if not place or not window:
        raise ValueError("the station or analysis line is different")
    first, last = day(window[2]), day(window[3])
    if not first < last <= today:
        raise ValueError("the analysis dates are not possible")
    number, notes = int(place[1]), []
    latitude, longitude = angle(place[3], 29, 53), angle(place[4], 160, 180)
    if latitude is None or longitude is None:
        notes.append(f"LINZ's file gives latitude {place[3]} and longitude {place[4]}, which is not in New Zealand, so no position is given")
        latitude = longitude = None
    if place[2] != "180":
        notes.append(f"The file gives time zone {place[2]}, not 180, so the phases may not be for New Zealand standard time")
    labelled = re.match(r"\d+", name)
    if labelled and int(labelled[0]) != number:
        notes.append(f"The file is named {labelled[0]} but its contents say station {place[1]}")
    if int(window[1]) not in (number, number % 100, number % 10):
        notes.append(f"The analysis line in the file says station {window[1]}, not {place[1]}")
    if today.year - last.year > OLD_YEARS:
        notes.append(f"Measurements end on {last}, more than {OLD_YEARS} years ago")
    found, bad = {}, []
    for line in lines[start + 1:]:
        row = ROW.fullmatch(line)
        good = row and 0 <= float(row[10]) <= 360 and (float(row[9]) >= 0 or row[2] == "Z0")
        if not good or row[2] in found:
            bad.append(" ".join(line.split())[:80])
            continue
        if int(row[4]) != number or (row[7], row[8]) != (f"{last.month:02d}", f"{last.year % 100:02d}"):
            bad.append(" ".join(line.split())[:80] + " (another station or period)")
            continue
        found[row[2]] = {"number": int(row[1]), "constituent": row[2], "frequency_cycles_per_hour": float(row[3]),
                         "amplitude_cm": float(row[9]), "phase_g_degrees": float(row[10])}
    if "M2" not in found:
        raise ValueError("it has no readable M2 constituent")
    missing = sorted(set(range(1, max(one["number"] for one in found.values()) + 1)) - {one["number"] for one in found.values()})
    warnings = [f"{title[1]}: a row could not be read and was left out: {line}" for line in bad]
    if missing and not bad:
        warnings.append(f"{title[1]}: the file skips row {', '.join(map(str, missing))}")
    return {
        "station": title[1], "station_number": place[1], "latitude": -latitude if latitude is not None else None, "longitude": longitude,
        "measured_from": first.isoformat(), "measured_to": last.isoformat(),
        "reference_date": day(middle[1]).isoformat() if middle else None,
        "constituent_count": len(found), "notes": notes, "file": name, "constituents": list(found.values()),
    }, warnings


def find_archive(markup: str) -> tuple[str, str]:
    """The newest constituents ZIP linked from the page: its label and address."""
    try:
        empty_page.whole_list(markup)
        page = empty_page.read(markup)
    except ValueError as exc:
        raise SourceError(6, f"{CHANGED}{exc}") from None
    if [" ".join(page.lines(node, certain=True)) for node in page.find("h1")] != ["Tide constituents"]:
        raise SourceError(6, CHANGED + "this is not the Tide constituents page")
    found = {}
    for node in page.find("main a[href]"):
        url = urllib.parse.urljoin(PAGE, node.get("href"))
        name = urllib.parse.unquote(url.rpartition("/")[2])
        year = re.search(r"(?<!\d)(20\d\d)(?!\d)", name)
        if re.match(rf"https://{re.escape(HOST)}/sites/default/files/[^?#]+\.zip$", url, re.I) and "constituent" in name.casefold():
            found[url] = (int(year[1]) if year else 0, next(iter(page.lines(node, certain=True)), name))
    newest = [(label, url) for url, (year, label) in found.items() if year == max(y for y, _ in found.values())]
    if len(newest) != 1:
        raise SourceError(6, CHANGED + ("the page links to no constituents ZIP file" if not newest else "the page links to more than one newest ZIP file"))
    return newest[0]


def read_archive(body: bytes) -> tuple[list[dict], list[str]]:
    today = nztime.now().date()
    stations, warnings = [], []
    try:
        archive = zipfile.ZipFile(io.BytesIO(body))
        entries = [one for one in archive.infolist() if not one.is_dir() and not one.filename.startswith("__MACOSX/")]
    except (zipfile.BadZipFile, ValueError) as exc:
        raise SourceError(6, f"{CHANGED}the download is not a readable ZIP file") from exc
    if len(entries) > 1000:
        raise SourceError(6, CHANGED + "the ZIP file holds far more files than expected")
    for entry in entries:
        name = entry.filename.rpartition("/")[2]
        try:
            if not name.casefold().endswith(".txt") or entry.file_size > 200_000:
                raise ValueError("it is not a small text file")
            station, odd = parse_station(name, archive.read(entry).decode("latin-1"), today)
        except (ValueError, zipfile.BadZipFile, NotImplementedError, RuntimeError, EOFError, OSError) as exc:
            warnings.append(f"File {name} could not be read and was left out: {exc}")
            continue
        stations.append(station)
        warnings += odd
    if not stations:
        raise SourceError(6, CHANGED + "no station file in the ZIP file could be read")
    return sorted(stations, key=lambda one: plain(one["station"])), warnings


def fetch(url: str, whole: bool = False):
    try:
        if whole:
            return nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=20, max_bytes=5_000_000, same_page=True)[0]
        return nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=15, max_bytes=2_000_000, same_page=True)
    except nzfetch.Blocked as exc:
        raise SourceError(4, str(exc), exc.retry_after) from exc
    except nzfetch.UnexpectedReply as exc:
        raise SourceError(6, f"{CHANGED}{exc}") from exc
    except nzfetch.FetchError as exc:
        raise SourceError(5, f"network error: {exc}", exc.retry_after) from exc
    except nzfetch.WrongPage as exc:
        if "answered HTTP 202" in str(exc):
            raise SourceError(4, "network error: LINZ blocked this request with an empty reply (HTTP 202). Try again later.") from exc
        raise SourceError(6, f"{CHANGED}{exc}") from exc


def numbered(stations: list[dict], wanted: str) -> list[dict]:
    """The station with this number. If none has it, the one whose file LINZ named with it (GREEN ISLAND: 354, 254 inside)."""
    return ([one for one in stations if int(one["station_number"]) == int(wanted)]
            or [one for one in stations if re.match(rf"0*{int(wanted)}(?!\d)", one["file"])])


def choose(value: str, stations: list[dict], unread: list[str]) -> dict:
    wanted = plain(value)
    if wanted.isdigit():
        found = numbered(stations, wanted)
    else:
        found = [one for one in stations if plain(one["station"]) == wanted]
        found = found or [one for one in stations if len(wanted) > 2 and wanted in plain(one["station"])]
    if len(found) == 1:
        return found[0]
    if found:
        raise InputError(f"{value!r} matches more than one station: " + ", ".join(f"{one['station']} ({one['station_number']})" for one in found))
    lost = [line for line in unread if line.startswith("File ") and len(wanted) > 2 and wanted in plain(line.partition(" could not ")[0])]
    if lost:
        raise SourceError(6, CHANGED + lost[0])
    raise InputError(f"LINZ publishes no constituents for a station called {value!r}. Use a name or number from the stations command")


def constituent(value: str, stations: list[dict]) -> str:
    """A constituent name as LINZ writes it. One that no station has is an error."""
    known = {row["constituent"] for one in stations for row in one["constituents"]}
    wanted = value.strip().upper()
    if wanted not in known:
        raise InputError(f"No station has a constituent called {value!r}. LINZ uses: {', '.join(sorted(known))}")
    return wanted


def run(argv: list[str]) -> dict:
    meta = provenance(PAGE, OWNER, licence=LICENCE)
    extra = {}
    try:
        args = cli_args.parse(build_parser(), argv)
        for value in (getattr(args, "words", None), getattr(args, "station", None)):
            if value and not plain(value):
                raise InputError("Give a station name or number")
        release, url = find_archive(fetch(PAGE))
        meta["download_url"] = url
        stations, warnings = read_archive(fetch(url, whole=True))
        counts = {"stations_published": len(stations)}
        if args.command == "stations":
            wanted = plain(args.words or "")
            by_number = numbered(stations, wanted) if wanted.isdigit() else []
            chosen = [{key: value for key, value in one.items() if key != "constituents"} for one in stations
                      if one in by_number or wanted in plain(one["station"])]
            latest = max(one["measured_to"] for one in stations)
        elif args.command == "show":
            station = dict(choose(args.station, stations, warnings))
            if args.constituent:
                names = [constituent(one, stations) for one in args.constituent]
                station["constituents"] = [row for row in station["constituents"] if row["constituent"] in names]
                station["not_published_here"] = sorted(set(names) - {row["constituent"] for row in station["constituents"]})
            warnings = [line for line in warnings if line.startswith(station["station"] + ": ")]
            chosen, latest = [station], station["measured_to"]
        else:
            name = constituent(args.name, stations)
            keys = ("station", "station_number", "measured_from", "measured_to")
            chosen = [{**{key: one[key] for key in keys}, **{key: value for key, value in row.items() if key != "number"}}
                      for one in stations for row in one["constituents"] if row["constituent"] == name]
            extra["stations_without_it"] = [one["station"] for one in stations if name not in {row["constituent"] for row in one["constituents"]}]
            latest = max(one["measured_to"] for one in chosen)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except SourceError as exc:
        return error_envelope(exc.code, str(exc), meta, retry_after=exc.retry_after)
    meta = provenance(PAGE, OWNER, licence=LICENCE, latest_data=latest)
    meta.update(download_url=url, release=release, units=UNITS, caution=CAUTION, partial=bool(warnings), warnings=warnings,
                total=len(chosen), **counts, **extra)
    return result_envelope(chosen, meta)


def print_text(data: dict, command: str) -> None:
    meta = data["meta"]
    print(f"{meta['release']}: {meta['stations_published']} stations")
    if command == "stations":
        print(f"{meta['total']} listed. Position is degrees; dates are the period measured.")
    for one in data["results"]:
        line = f"{one['station']} ({one['station_number']}) | {one['measured_from']} to {one['measured_to']}"
        if command == "constituent":
            print(f"{line} | {one['constituent']} {one['amplitude_cm']} cm, {one['phase_g_degrees']}°")
            continue
        where = f"{one['latitude']}, {one['longitude']}" if one["latitude"] is not None else "position not usable"
        print(f"{line} | {where} | {one['constituent_count']} constituents")
        for note in one["notes"]:
            print("  Note:", note)
        for row in one.get("constituents", []):
            print(f"  {row['constituent']:<5} {row['amplitude_cm']:>9.4f} cm  {row['phase_g_degrees']:>6.2f}°  {row['frequency_cycles_per_hour']:.8f} cycles/hour")
        for name in one.get("not_published_here", []):
            print(f"  {name}: LINZ publishes no value for this station")
    if meta.get("stations_without_it"):
        print("No published value at:", ", ".join(meta["stations_without_it"]))
    for warning in meta["warnings"]:
        print("Warning:", warning)
    if command != "stations":
        print("Phase is LINZ's column G, for clock times in New Zealand standard time (UTC+12) all year. Z0 is", UNITS["Z0"] + ".")
    print(meta["caution"])
    print(f"Source: {OWNER}, {LICENCE}. {meta['source_url']} Retrieved {meta['retrieved_at']}")


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    data = run(argv)
    error = data.get("error")
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        print_text(data, argv[0])
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main())
