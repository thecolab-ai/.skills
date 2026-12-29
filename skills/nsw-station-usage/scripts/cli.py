#!/usr/bin/env python3
"""Read monthly Opal counts by location and station type."""
import argparse
import csv
from datetime import datetime, timezone
import io
import json
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit
import re
import sys
import unicodedata
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

OWNER = "Transport for NSW"
HOST = "opendata.transport.nsw.gov.au"
CATALOGUE = "https://opendata.transport.nsw.gov.au/data/api/3/action/package_show?id=train-station-entries-and-exits-data"
URL = "https://opendata.transport.nsw.gov.au/data/dataset/3977df59-a1fa-422e-91ff-cfaeac355cc9/resource/f8bb2918-0540-4bb3-9ccf-f7aef04d4249/download/entry_exit.csv"
ZONE = "Australia/Sydney"
NOTE = ("Monthly Opal entries and exits, not unique riders. Keep Metro Shared separate. "
        "Less than 50 means the exact count is withheld. Missing locations are unknown.")


import html, re, unicodedata


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def search_key(value):
    return re.sub(r"[\W_]+", " ", plain(value)).strip()


def wharf_key(text):
    # The file uses both "No. 3 Wharf" and "Wharf 1".
    text = re.sub(r"\bwharves\b", "wharf", text)
    return re.sub(r"\b(?:no )?(\d+) wharf\b", r"wharf \1", text)


def month_index(month):
    day = datetime.strptime(month, "%Y-%m")
    if len(month) != 7:
        raise ValueError("Invalid reporting month")
    return day.year * 12 + day.month


def select(body, args, current, meta):
    reader = csv.reader(io.StringIO(body.decode("utf-8-sig"), newline=""), strict=True)
    if next(reader, None) != ["MonthYear", "Station", "Station_Type", "Entry_Exit", "Trip"]:
        raise ValueError("Changed usage headings")
    pairs = {}
    months = set()
    skipped = []
    damaged_events = set()
    for line, row in enumerate(reader, 2):
        try:
            stamp, raw, kind, event = row[:4]
            month = stamp[:7]
            if stamp[7:] != "-01 00:00:00.000":
                raise ValueError
            if not raw.strip() or not kind.strip() or event not in ("Entry", "Exit"):
                raise ValueError
            key = (month, " ".join(raw.split()), kind)
            if len(row) != 5:
                # Withhold a competing count even if the damaged copy comes first.
                damaged_events.add((key, event))
                raise ValueError
            if month not in months:
                month_index(month)
                months.add(month)
        except ValueError:
            label = " ".join(row[:4]).strip() or "unnamed"
            skipped.append(f"row {line} ({label})")
            continue
        count = row[4]
        values = pairs.setdefault(key, {})
        if event in values:
            values[event] = None
        elif count == "Less than 50":
            values[event] = (None, count)
        elif count.isascii() and count.isdigit():
            try:
                values[event] = (int(count), count)
            except ValueError:
                values[event] = None
        else:
            values[event] = None
    for key, event in damaged_events:
        if key in pairs:
            pairs[key][event] = None
    issues = []
    usable = False
    for (month, station, kind), values in pairs.items():
        for event in ("Entry", "Exit"):
            if not values.get(event):
                issues.append(f"{month} {station} ({kind}) {event}")
                values[event] = (None, "unknown")
            else:
                usable = True
    warning = NOTE
    if skipped:
        warning += f" Skipped {len(skipped)} unreadable records: " + ", ".join(skipped)
        meta.update(partial=True, skipped_count=len(skipped), warning=warning)
    if not usable:
        raise ValueError("No readable entry or exit counts")
    latest = max(months)
    lag = month_index(current) - month_index(latest)
    if lag < 0:
        raise ValueError("Future month in file")
    selected = args.month or latest
    if selected not in months:
        if skipped:
            raise ValueError(f"Cannot verify month {selected}. {warning}")
        raise Invalid(f"No such month in the active file ({min(months)} to {latest})")
    if issues:
        warning += f" Missing, invalid or duplicate counts ({len(issues)}): " + ", ".join(issues)
        meta.update(partial=True, unknown_count=len(issues))
    if lag > 2:
        warning += " Possibly stale release over two months behind."
    if selected == current:
        warning += " Current month may be incomplete."
    if selected == "2024-10":
        warning += " The file includes October but the resource title starts in November 2024. Coverage uncertain."
    rows = []
    total = 0
    query = search_key(args.station)
    alias = wharf_key(query)
    for (month, station, kind), values in pairs.items():
        if month != selected:
            continue
        total += 1
        name = search_key(station)
        if query not in name and not (kind == "Ferry" and alias in wharf_key(name)):
            continue
        rows.append(dict(station=station, station_type=kind, month=month,
                         entries=values["Entry"][0], exits=values["Exit"][0],
                         entry_label=values["Entry"][1], exit_label=values["Exit"][1]))
    if any(row["station"].upper() == "UNKNOWN" for row in rows):
        warning += " UNKNOWN is the publisher category for a tap on with no tap off, not a station."
    meta.update(latest_data=latest, month=selected, timezone=ZONE, warning=warning,
                total=total, returned=len(rows), paging_complete=True)
    if not rows and skipped:
        raise ValueError("Cannot verify station in partial file. " + warning)
    if not rows:
        raise Invalid("No matching station or wharf in that month. Counts unknown")
    return result_envelope(rows, meta)


def checked_bytes(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != expected.hostname or actual.port not in (None, 443)
            or unquote(actual.path).rstrip("/") != unquote(expected.path).rstrip("/")
            or parse_qs(actual.query, keep_blank_values=True) != parse_qs(expected.query, keep_blank_values=True)):
        raise ValueError("Redirect changed the requested dataset or query")
    return body


def catalogue():
    raw = checked_bytes(CATALOGUE, timeout=15, max_bytes=300_000, allowed_hosts={HOST},
                        expect_json=True, accept="application/json,*/*")
    return json.loads(raw)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("station", type=lambda s: " ".join(s.split()), help="part of a station or wharf name")
    parser.add_argument("--month", help="YYYY-MM, defaults to latest month in the file")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence="CC BY 4.0")
    try:
        args = parser.parse_args(argv)
        if not search_key(args.station):
            raise Invalid("Supply a station or wharf name")
        if args.month is not None:
            try:
                month_index(args.month)
            except ValueError:
                raise Invalid("Use YYYY-MM for the reporting month") from None
        package = catalogue()
        resource, = (r for r in package["result"]["resources"] if r["url"] == URL)
        if package["success"] is not True or resource["format"] != "CSV" or type(resource["size"]) is not int:
            raise ValueError("Changed resource metadata")
        modified = datetime.fromisoformat(resource["last_modified"]).date()
        age = (datetime.now(timezone.utc).date() - modified).days
        if age < 0:
            raise ValueError("Future resource date")
        meta.update(file_modified=str(modified), catalogue_url=CATALOGUE)
        body = checked_bytes(URL, timeout=18, allowed_hosts={HOST}, max_bytes=8000000)
        meta["retrieved_at"] = provenance(URL, OWNER)["retrieved_at"]
        if len(body) != resource["size"]:
            raise ValueError("Incomplete or changed CSV size")
        return select(body, args, datetime.now(ZoneInfo(ZONE)).strftime("%Y-%m"), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Sydney time zone data", meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta,
                              retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, csv.Error, OverflowError) as exc:
        return error_envelope(6, f"Cannot verify NSW monthly station usage: {exc}", meta)


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, URL)
        print("{month} ({timezone}) | latest month {latest_data} | file modified {file_modified} | "
              "retrieved {retrieved_at} | {returned} of {total} listings\n{warning}".format(**data["meta"]))
        for row in data["results"]:
            print("{station} ({station_type}) | entries {entry_label} | exits {exit_label}".format(**row))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
