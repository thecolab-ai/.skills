#!/usr/bin/env python3
"""Read Melbourne's annual CLUE dining seat or bar patron records."""
import re
import html
import unicodedata
import argparse
from datetime import datetime
import json
from pathlib import Path
import sys
from urllib.parse import urlencode
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "data.melbourne.vic.gov.au"
ZONE = "Australia/Melbourne"
TABLES = {"seats": "cafes-and-restaurants-with-seating-capacity", "patrons": "bars-and-pubs-with-patron-capacity"}
CREDIT = "City of Melbourne, CLUE. CC BY 4.0. Selected fields and filtered rows."
NOTE = ("Historical census rows. Dining seats and patron counts are separate measures. "
        "Missing rows or counts are unknown. No current occupancy, trading status or licence limit.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fold(value):
    return plain(value)


def fetch(url):
    data = empty_page.no_error(nzfetch.fetch_json(url, allowed_hosts=[HOST], max_bytes=4_000_000, timeout=20, same_page=True))
    if isinstance(data, dict) and ("error" in data or "error_code" in data):
        raise ValueError("the source reported an error")
    return data


def read_year(table, year):
    base = f"https://{HOST}/api/explore/v2.1/catalog/datasets/{TABLES[table]}/"
    where = f"census_year=date'{year}'"
    info = fetch(base + "records?" + urlencode(dict(where=where, limit=1)))
    count = info["total_count"]
    if (type(count) is not int or count < 0 or not isinstance(info["results"], list)
            or len(info["results"]) != min(count, 1)):
        raise ValueError("Invalid annual count")
    url = base + "exports/json?" + urlencode(dict(where=where))
    rows = fetch(url)
    if not isinstance(rows, list) or len(rows) != count:
        raise ValueError("Annual export size differs from published count")
    return rows, url


def position(r):
    x, y = r.get("longitude"), r.get("latitude")
    if x is None and y is None:
        return None
    if type(x) in (float, int) and type(y) in (float, int) and -180 <= x <= 180 and -90 <= y <= 90:
        return [x, y]
    return None


def record(r, args):
    keys = ["trading_name", "business_address", "clue_small_area", "property_id"]
    metric = "number_of_" + args.table
    if args.table == "seats":
        keys.extend(["seating_type", "industry_anzsic4_description"])
    values = {k: r[k] for k in keys}
    if not all(v is None or isinstance(v, str) for v in values.values()):
        raise ValueError("Invalid field")
    if not all((values[k] or "").strip() for k in ("trading_name", "business_address", "clue_small_area")):
        raise ValueError("Missing business information")
    if args.table == "seats" and values["seating_type"] not in ("Seats - Indoor", "Seats - Outdoor"):
        raise ValueError("Unrecognised seat type")
    value = r[metric]
    if value is not None and (type(value) is not int or value < 0):
        raise ValueError("Invalid count")
    values[metric] = value
    values["census_year"] = r["census_year"]
    return values


def select(rows, args, meta):
    results, skipped, unmapped = [], [], []
    missing_positions = 0
    for i, raw in enumerate(rows, 1):
        label = f"row {i}"
        if isinstance(raw, dict) and isinstance(raw.get("trading_name"), str):
            label += " " + raw["trading_name"]
        try:
            if not isinstance(raw, dict) or raw.get("census_year") != str(args.year):
                raise ValueError("Wrong census year")
            row = record(raw, args)
        except (ValueError, KeyError):
            skipped.append(label)
            continue
        if args.area and plain(args.area) != plain(row["clue_small_area"]):
            continue
        if args.search and not any(fold(args.search) in fold(row[k])
                                   for k in ("trading_name", "business_address")):
            continue
        if args.seating and row["seating_type"] != "Seats - " + args.seating.title():
            continue
        xy = position(raw)
        if xy is None:
            missing_positions += 1
        if args.bbox:
            if xy is None:
                unmapped.append(label)
                continue
            w, s, e, n = args.bbox
            if not (w <= xy[0] <= e and s <= xy[1] <= n):
                continue
        if args.format == "geojson":
            geometry = dict(type="Point", coordinates=xy) if xy else None
            results.append(dict(type="Feature", properties=row, geometry=geometry))
        else:
            results.append(dict(row, coordinates=xy))
    warning = NOTE
    if not rows:
        warning += " No venues listed in this annual export. Coverage unknown."
    if missing_positions:
        warning += f" Missing coordinates in {missing_positions} matching rows."
    omitted = skipped + unmapped
    if omitted:
        warning += f" Partial coverage. Skipped {len(omitted)} unverifiable rows: " + ", ".join(omitted)
    meta.update(total=len(rows), returned=len(results), paging_complete=True, partial=bool(omitted),
                notice=warning, skipped=len(omitted), skipped_rows=omitted, missing_positions=missing_positions,
                latest_data=str(args.year), unit=args.table, timezone=ZONE)
    if rows and not results:
        if omitted:
            return error_envelope(6, "No verified matches. " + warning, meta)
        return error_envelope(2, "No verified match for these filters. " + warning, meta)
    return (geojson_envelope if args.format == "geojson" else result_envelope)(results, meta)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="table", required=True)
    parser.set_defaults(seating=None)
    for name in TABLES:
        command = commands.add_parser(name, allow_abbrev=False)
        command.add_argument("year", type=int, help="CLUE census year")
        command.add_argument("--search", help="part of trading name or business address")
        command.add_argument("--area", help="full CLUE small area name")
        if name == "seats":
            command.add_argument("--seating", choices=("indoor", "outdoor"))
        add_spatial_arguments(command)
        command.add_argument("--json", action="store_true", help="machine-readable output")
    table = "seats"

    def source():
        url = f"https://{HOST}/explore/dataset/{TABLES[table]}/"
        return provenance(url, "City of Melbourne", licence=CREDIT)

    try:
        args = parser.parse_args(argv)
        table = args.table
        if not 2002 <= args.year <= datetime.now(ZoneInfo(ZONE)).year:
            raise Invalid("Choose a census year from 2002 through the current year")
        if any(s is not None and not fold(s) for s in (args.area, args.search)):
            raise Invalid("Supply non-blank search terms")
        rows, url = read_year(table, args.year)
        meta = source()
        meta["export_url"] = url
        return select(rows, args, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), source())
    except ZoneInfoNotFoundError:
        return error_envelope(3, f"Missing time zone data for {ZONE}", source())
    except nzfetch.UnexpectedReply as exc:
        return error_envelope(6, f"Unexpected response: {exc}", source())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"Network error: {exc}", source(), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
        return error_envelope(6, f"Cannot verify CLUE export: {exc}", source())


def main(argv):
    data = lookup(argv)
    if "--json" in argv or "--format" in argv or any(a.startswith("--format=") for a in argv):
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print("{returned} of {total} rows | {latest_data} {unit} | {notice}".format(**meta))
        for row in data["results"]:
            count = row["number_of_" + meta["unit"]]
            print(row["trading_name"], row["business_address"], row["clue_small_area"],
                  row.get("seating_type", "Patrons"), count if count is not None else "unknown", sep=" | ")
        print("{licence} | {source_url} | retrieved {retrieved_at}".format(**meta))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
