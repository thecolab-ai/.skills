#!/usr/bin/env python3
"""Read published Abel Tasman AquaTaxi times by stop and season."""
import argparse
from datetime import datetime, timezone
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://aquataxi.co.nz/trips/water-taxi/"
OWNER = "Marahau Water Taxis Ltd (Abel Tasman AquaTaxi)"
LICENCE = "Copyright Abel Tasman AquaTaxi. No open licence identified."
BAYS = ["Anchorage", "Torrent Bay", "Bark Bay", "Onetahuti", "Awaroa"]
SEASONS = ("summer", "winter")
WARNING = ("Separate stop times only. Columns can run backwards between stops. "
           "Do not infer through sailings. Blanks are unknown. Times and prices may change.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def single(pattern, page, label):
    values = re.findall(pattern, page, re.S)
    if len(values) != 1:
        raise ValueError(f"Expected one {label}")
    return values[0]


def stop_rows(table, direction, base, note):
    stops = [base, *BAYS, "Totaranui"]
    if direction == "South":
        stops.reverse()
    stops[-1] += " (Arrival)"
    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    if len(rows) != len(stops) + 1 or table.count("<tr") != len(rows):
        raise ValueError("Missing or extra stop rows")
    width = None
    records = []
    for expected, row in zip(["Departure", *stops], rows):
        cells = [clean(cell) for cell in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)]
        if len(cells) < 2 or len(cells) != row.count("<td") or "colspan" in row or "rowspan" in row:
            raise ValueError("Changed timetable columns")
        label, *times = cells
        restricted = expected == "Torrent Bay"
        if re.sub(r"\s*\*\*$", "", label) != expected or label.endswith("**") != restricted:
            raise ValueError("Changed stop or restriction")
        if expected == "Departure":
            if any(times):
                raise ValueError("Changed timetable header")
            width = len(times)
            continue
        if len(times) != width or (not restricted and not any(times)):
            raise ValueError(f"Incomplete row for {expected}")
        for value in times:
            if value and not re.fullmatch(r"(?:(?:[01]?\d|2[0-3]):|[01]\d|2[0-3])[0-5]\d", value):
                raise ValueError(f"Invalid time at {expected}")
        records.append(dict(direction=direction.lower() + "bound", stop=expected,
                            times=[v or None for v in times], restriction=note if restricted else None))
    return records


def parse(page, season):
    if "</html>" not in page or page.count("<table") != 4:
        raise ValueError("Incomplete or changed timetable page")
    stamp = single(r'"dateModified":"([^"]+)"', page, "page modification timestamp")
    updated = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if updated.tzinfo is None or updated > datetime.now(timezone.utc):
        raise ValueError("Missing time zone or future modification date")
    fare = clean(single(r'<div id="single-trip-from">(.*?)</div>', page, "one-way starting fare"))
    if not re.fullmatch(r"From \$[1-9]\d*(?:\.\d{2})?", fare):
        raise ValueError("Unexpected one-way fare format")
    panels = re.findall(r'role="tab"[^>]*>((?:SUMMER|WINTER)<br>[^<]+)</div>\s*'
                        r'<div [^>]*role="tabpanel"[^>]*>(.*?)</div>', page, re.S)
    if len(panels) != 2:
        raise ValueError("Missing or extra seasonal panels")
    selected = None
    for key, (title, panel) in zip(SEASONS, panels):
        if not re.fullmatch(key.upper() + r" \([^()]+\)", clean(title)):
            raise ValueError("Unexpected season heading")
        tables = re.findall(r"<h4>(North|South) bound time table</h4>\s*<table>(.*?)</table>"
                            r"\s*(?:<p>)?\*\*\(([^<)]+)\)", panel, re.S)
        if [t[0] for t in tables] != ["North", "South"] or panel.count("<table") != 2:
            raise ValueError("Missing direction or Torrent Bay footnote")
        records = []
        base = "Kaiteriteri / Marahau" if key == "summer" else "Marahau"
        for direction, table, note in tables:
            if not clean(note):
                raise ValueError("Missing Torrent Bay restriction")
            records.extend(stop_rows(table, direction, base, clean(note)))
        if key == season:
            selected = records, clean(title), stamp, fare
    return selected


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("season", choices=SEASONS)
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        page = nzfetch.fetch_text(URL, timeout=10, allowed_hosts={"aquataxi.co.nz"})
        rows, title, stamp, fare = parse(page, args.season)
    except InputError as exc:
        code, message, retry = 2, str(exc), None
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = f"network error: {exc}", exc.retry_after
    except ValueError as exc:
        code, message, retry = 6, f"Timetable format error: {exc}", None
    else:
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=stamp)
        meta.update(season=title, timezone="Pacific/Auckland", one_way_starting_fare=fare,
                    total=len(rows), paging_complete=True, freshness="unknown", warning=WARNING)
        if args.json:
            print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
        else:
            print(f"{title} | Pacific/Auckland | One way: {fare}")
            print(WARNING)
            for row in rows:
                times = "  ".join(v or "—" for v in row["times"])
                print(f"{row['direction']} | {row['stop']} | {times}  {row['restriction'] or ''}".rstrip())
            print(f"{URL} | Page modified {stamp} | Retrieved {meta['retrieved_at']}")
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(URL, OWNER, licence=LICENCE), retry_after=retry)))
    else:
        print(f"{URL} | {message}", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
